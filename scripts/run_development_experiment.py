"""Run the real-data, development-only forecasting experiment.

This deliberately does not modify the paper's 2024 validation / 2025 test protocol.
"""
from pathlib import Path
import hashlib, json, platform, sys
import joblib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import sklearn
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBRegressor

ROOT = Path(__file__).resolve().parents[1]
PANEL = ROOT / "outputs/exploratory/real_targets/panel.csv"
PAIRS = ROOT / "outputs/exploratory/real_targets/matched_split.csv"
OUT = ROOT / "outputs/exploratory/development_models"
SEED = 20271210
SAT = ["sand_percent", "sand_lag2", "season_sin", "season_cos"]
WEATHER = ["weather_wind_mean_ms", "weather_wind_max_ms", "weather_temperature_mean_k", "weather_rainfall_sum_m", "weather_relative_humidity_mean"]

def sha(path):
    h=hashlib.sha256(); h.update(path.read_bytes()); return h.hexdigest()

def metric(y, pred, change, current):
    return {"n": int(len(y)), "mae_pp": mean_absolute_error(y,pred), "rmse_pp": mean_squared_error(y,pred)**.5,
            "r2": r2_score(y,pred) if len(y)>1 else None,
            "change_mae_pp": mean_absolute_error(y-current,pred-current)}

def main():
    OUT.mkdir(parents=True, exist_ok=True); (OUT/"models").mkdir(exist_ok=True); (OUT/"figures").mkdir(exist_ok=True)
    panel=pd.read_csv(PANEL); pairs=pd.read_csv(PAIRS); pairs=pairs[pairs.role != "dropped"]
    d=pairs.merge(panel,on=["corridor_id","segment_id","issue_quarter","target_quarter"],validate="one_to_one")
    d=d.dropna(subset=["target_sand_percent",*SAT,*WEATHER]).copy()
    d["target_year"]=d.target_quarter.str[:4].astype(int)
    train=d[d.target_year<=2022].copy(); val=d[d.target_year==2023].copy()
    audit={"panel_rows":len(panel),"matched_pairs":len(d),"duplicate_keys":int(d.duplicated(["corridor_id","segment_id","issue_quarter","target_quarter"]).sum()),
           "train_rows":len(train),"validation_rows":len(val),"train_quarters":sorted(train.target_quarter.unique()),"validation_quarters":sorted(val.target_quarter.unique()),
           "corridors":d.corridor_id.value_counts().to_dict(),"missing_values":d.isna().sum().to_dict(),
           "constant_features":{c:float(d[c].nunique()) for c in [*SAT,*WEATHER] if d[c].nunique()<=1},
           "coverage_min":float(d.valid_coverage.min()),"coverage_max":float(d.valid_coverage.max()),
           "provisional_only":True,"split_rule":"target year <=2022 train; 2023 target year validation"}
    (OUT/"panel_audit.json").write_text(json.dumps(audit,indent=2))
    ytr=train.target_sand_percent; yv=val.target_sand_percent; current=val.sand_percent
    specs={"linear_regression":(SAT,LinearRegression()),"random_forest":(SAT,RandomForestRegressor(n_estimators=250,min_samples_leaf=3,max_features=.8,random_state=SEED,n_jobs=1)),"xgboost_satellite":(SAT,XGBRegressor(n_estimators=120,max_depth=2,learning_rate=.04,subsample=.9,colsample_bytree=.9,reg_alpha=.1,objective="reg:squarederror",random_state=SEED,n_jobs=1,verbosity=0)),"xgboost_weather":(SAT+WEATHER,XGBRegressor(n_estimators=120,max_depth=2,learning_rate=.04,subsample=.9,colsample_bytree=.9,reg_alpha=.1,objective="reg:squarederror",random_state=SEED,n_jobs=1,verbosity=0))}
    preds=[]; models={}
    # Baselines are trained only from the development training window.
    means=train.groupby(["corridor_id","segment_id"]).target_sand_percent.mean()
    hist={(r.corridor_id,r.segment_id,r.target_quarter):r.target_sand_percent for r in train.itertuples()}
    def prev(q):
        y=int(q[:4]); qn=int(q[-1]); return f"{y-1}Q4" if qn==1 else f"{y}Q{qn-1}"
    baseline={"persistence":val.sand_percent.to_numpy(),"historical_segment_mean":np.array([means.get((r.corridor_id,r.segment_id),train.target_sand_percent.mean()) for r in val.itertuples()]),"seasonal_naive":np.array([hist.get((r.corridor_id,r.segment_id,prev(r.target_quarter)),np.nan) for r in val.itertuples()])}
    for name,p in baseline.items():
        ok=np.isfinite(p); yy=yv.to_numpy()[ok]; cc=current.to_numpy()[ok]; pp=np.clip(p[ok],0,100)
        preds += [{"model":name,"corridor_id":r.corridor_id,"segment_id":r.segment_id,"issue_quarter":r.issue_quarter,"target_quarter":r.target_quarter,"observed":r.target_sand_percent,"current":r.sand_percent,"prediction":float(x)} for r,x in zip(val.loc[ok].itertuples(),pp)]
    for name,(features,est) in specs.items():
        prep=ColumnTransformer([( "num",Pipeline([("impute",SimpleImputer(strategy="median")),("scale",StandardScaler())]),features)])
        pipe=Pipeline([("preprocess",prep),("model",est)]); pipe.fit(train[features],ytr); models[name]=pipe
        p=np.clip(pipe.predict(val[features]),0,100)
        joblib.dump({"pipeline":pipe,"features":features,"seed":SEED,"train_keys":train[["corridor_id","segment_id","issue_quarter","target_quarter"]].to_dict("records"),"provisional_target":True},OUT/"models"/(name+".joblib"))
        preds += [{"model":name,"corridor_id":r.corridor_id,"segment_id":r.segment_id,"issue_quarter":r.issue_quarter,"target_quarter":r.target_quarter,"observed":r.target_sand_percent,"current":r.sand_percent,"prediction":float(x)} for r,x in zip(val.itertuples(),p)]
    pred=pd.DataFrame(preds); pred["error"]=pred.prediction-pred.observed; pred["absolute_error"]=pred.error.abs(); pred["observed_change_pp"]=pred.observed-pred.current; pred["predicted_change_pp"]=pred.prediction-pred.current
    pred.to_csv(OUT/"validation_predictions.csv",index=False)
    metrics=[]
    for name,g in pred.groupby("model"):
        metrics.append({"model":name,**metric(g.observed.to_numpy(),g.prediction.to_numpy(),g.observed_change_pp.to_numpy(),g.current.to_numpy())})
    mf=pd.DataFrame(metrics); base=mf.set_index("model").loc["persistence","mae_pp"]; mf["improvement_vs_persistence_pct"]=(base-mf.mae_pp)/base*100; mf.to_csv(OUT/"metrics.csv",index=False); (OUT/"metrics.json").write_text(mf.to_json(orient="records",indent=2))
    plt.figure(figsize=(9,5)); plt.bar(mf.model,mf.mae_pp); plt.xticks(rotation=30,ha="right"); plt.ylabel("MAE (percentage points)"); plt.title("Development validation: provisional targets"); plt.tight_layout(); plt.savefig(OUT/"figures/model_mae.png",dpi=160); plt.close()
    for name in mf.model:
        g=pred[pred.model==name]; plt.scatter(g.observed,g.prediction,s=12,label=name,alpha=.6)
    plt.plot([0,100],[0,100],"k--"); plt.xlabel("Observed provisional sand cover"); plt.ylabel("Predicted"); plt.legend(fontsize=7); plt.tight_layout(); plt.savefig(OUT/"figures/actual_vs_predicted.png",dpi=160); plt.close()
    fi=[]
    for name in ("linear_regression","random_forest","xgboost_satellite","xgboost_weather"):
        model=models[name].named_steps["model"]; features=specs[name][0]
        vals = model.feature_importances_ if hasattr(model, "feature_importances_") else np.abs(model.coef_)
        fi += [{"model":name,"feature":f,"importance":float(v)} for f,v in zip(features,vals)]
    pd.DataFrame(fi).to_csv(OUT/"feature_importance.csv",index=False)
    manifest={"status":"development_only","seed":SEED,"panel_sha256":sha(PANEL),"pairs_sha256":sha(PAIRS),"python":platform.python_version(),"sklearn":sklearn.__version__,"models":list(specs),"final_protocol_untouched":True}
    (OUT/"reproducibility_manifest.json").write_text(json.dumps(manifest,indent=2))
    print(json.dumps({"train":len(train),"validation":len(val),"metrics":metrics},indent=2))
if __name__=="__main__": main()
