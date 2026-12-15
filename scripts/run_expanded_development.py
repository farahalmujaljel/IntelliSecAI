"""Expanded real-data development experiment; final 2024/2025 protocol is untouched."""
from pathlib import Path
import json, hashlib, platform
import joblib, numpy as np, pandas as pd
import matplotlib.pyplot as plt
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestRegressor
from sklearn.inspection import permutation_importance
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LinearRegression, Ridge, ElasticNet
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBRegressor

ROOT=Path(__file__).resolve().parents[1]; OUT=ROOT/'outputs/exploratory/development_models_expanded'; OUT.mkdir(parents=True,exist_ok=True)
(OUT/'models').mkdir(exist_ok=True); (OUT/'figures').mkdir(exist_ok=True)
PANEL=ROOT/'outputs/exploratory/real_targets/panel.csv'; PAIRS=ROOT/'outputs/exploratory/real_targets/matched_split.csv'; SEED=20271210
SAT=['sand_percent','sand_lag2','season_sin','season_cos']; WEATHER=['weather_wind_mean_ms','weather_wind_max_ms','weather_temperature_mean_k','weather_rainfall_sum_m','weather_relative_humidity_mean']
GROUPS={'historical_sand':SAT[:2],'seasonal_satellite':SAT,'weather_only':WEATHER,'satellite_weather':SAT+WEATHER}

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def pipe(model,cols): return Pipeline([('impute',SimpleImputer(strategy='median')),('scale',StandardScaler()),('model',model)])
def scores(y,p,current):
    return {'n':len(y),'mae_pp':mean_absolute_error(y,p),'rmse_pp':mean_squared_error(y,p)**.5,'r2':r2_score(y,p),'bias_pp':float(np.mean(p-y)),'change_mae_pp':mean_absolute_error(y-current,p-current),'change_rmse_pp':mean_squared_error(y-current,p-current)**.5}
def main():
    panel=pd.read_csv(PANEL); pairs=pd.read_csv(PAIRS); pairs=pairs[pairs.role!='dropped']; d=pairs.merge(panel,on=['corridor_id','segment_id','issue_quarter','target_quarter'],validate='one_to_one').dropna(subset=['target_sand_percent',*SAT,*WEATHER]).copy(); d['year']=d.target_quarter.str[:4].astype(int)
    tr=d[d.year<=2022].copy(); va=d[d.year==2023].copy(); y=va.target_sand_percent.to_numpy(); current=va.sand_percent.to_numpy()
    # Every model and feature group uses this exact 2023Q1 key set.
    keys=va[['corridor_id','segment_id','issue_quarter','target_quarter']]; keys.to_csv(OUT/'common_validation_keys.csv',index=False)
    specs=[]
    for group,cols in GROUPS.items():
        specs += [(group+'__ols',cols,LinearRegression()),(group+'__ridge',cols,Ridge(alpha=10.0)),(group+'__elastic_net',cols,ElasticNet(alpha=.03,l1_ratio=.2,max_iter=10000,random_state=SEED))]
        if group in ('seasonal_satellite','satellite_weather'):
            specs += [(group+'__random_forest',cols,RandomForestRegressor(n_estimators=250,max_depth=4,min_samples_leaf=5,max_features=.8,random_state=SEED,n_jobs=1)),(group+'__xgboost',cols,XGBRegressor(n_estimators=100,max_depth=2,min_child_weight=5,learning_rate=.03,subsample=.9,colsample_bytree=.8,reg_alpha=.2,reg_lambda=2,objective='reg:squarederror',random_state=SEED,n_jobs=1,verbosity=0))]
    records=[]; pred=[]; explain=[]
    for name,cols,est in specs:
        m=pipe(est,cols); m.fit(tr[cols],tr.target_sand_percent); p=np.clip(m.predict(va[cols]),0,100); records.append({'model':name,**scores(y,p,current)}); pred.extend(pd.DataFrame({'model':name,'corridor_id':va.corridor_id,'segment_id':va.segment_id,'issue_quarter':va.issue_quarter,'target_quarter':va.target_quarter,'observed':y,'current':current,'prediction':p}).to_dict('records'))
        joblib.dump({'pipeline':m,'features':cols,'seed':SEED,'development_only':True},OUT/'models'/(name+'.joblib'))
        base=m.named_steps['model']; vals=base.coef_ if hasattr(base,'coef_') else getattr(base,'feature_importances_',None)
        if vals is not None: explain += [{'model':name,'feature':f,'value':float(v)} for f,v in zip(cols,vals)]
    # Baselines on the same validation keys.
    means=tr.groupby(['corridor_id','segment_id']).target_sand_percent.mean(); hist={(r.corridor_id,r.segment_id,r.target_quarter):r.target_sand_percent for r in tr.itertuples()}
    def prev(q): y=int(q[:4]); qn=int(q[-1]); return f'{y-1}Q4' if qn==1 else f'{y}Q{qn-1}'
    for name,p in [('persistence',current),('historical_segment_mean',np.array([means.get((r.corridor_id,r.segment_id),tr.target_sand_percent.mean()) for r in va.itertuples()])),('seasonal_naive',np.array([hist.get((r.corridor_id,r.segment_id,prev(r.target_quarter)),tr.target_sand_percent.mean()) for r in va.itertuples()]))]:
        records.append({'model':name,**scores(y,p,current)}); pred.extend(pd.DataFrame({'model':name,'corridor_id':va.corridor_id,'segment_id':va.segment_id,'issue_quarter':va.issue_quarter,'target_quarter':va.target_quarter,'observed':y,'current':current,'prediction':p}).to_dict('records'))
    metrics=pd.DataFrame(records); persistence=float(metrics.loc[metrics.model=='persistence','mae_pp'].iloc[0]); metrics['improvement_vs_persistence_pct']=(persistence-metrics.mae_pp)/persistence*100; metrics.to_csv(OUT/'model_comparison.csv',index=False); metrics.to_json(OUT/'model_comparison.json',orient='records',indent=2); pd.DataFrame(pred).to_csv(OUT/'validation_predictions.csv',index=False); pd.DataFrame(explain).to_csv(OUT/'coefficients_and_importance.csv',index=False)
    # Expanding-window CV, selecting no hyperparameters on the final validation quarter.
    cv=[]; quarters=sorted(tr.target_quarter.unique())
    for q in quarters[1:]:
        train=tr[tr.target_quarter<q]; test=tr[tr.target_quarter==q]
        if len(train)<50 or test.empty: continue
        for group,cols in GROUPS.items():
            for label,est in [('ols',LinearRegression()),('ridge',Ridge(alpha=10.0)),('xgb',XGBRegressor(n_estimators=80,max_depth=2,min_child_weight=5,learning_rate=.03,reg_alpha=.2,reg_lambda=2,objective='reg:squarederror',random_state=SEED,n_jobs=1,verbosity=0))]:
                m=pipe(est,cols); m.fit(train[cols],train.target_sand_percent); p=np.clip(m.predict(test[cols]),0,100); cv.append({'fold_validation_quarter':q,'feature_group':group,'model':label,**scores(test.target_sand_percent.to_numpy(),p,test.sand_percent.to_numpy())})
    pd.DataFrame(cv).to_csv(OUT/'expanding_window_cv.csv',index=False)
    # Figures.
    plt.figure(figsize=(10,5)); plt.bar(metrics.model,metrics.mae_pp); plt.xticks(rotation=65,ha='right',fontsize=7); plt.ylabel('MAE (pp)'); plt.title('Development validation comparison'); plt.tight_layout(); plt.savefig(OUT/'figures/model_comparison_mae.png',dpi=160); plt.close()
    plt.figure(figsize=(6,5)); best=metrics.sort_values('mae_pp').iloc[0].model; g=pd.DataFrame(pred).query('model==@best'); plt.scatter(g.observed,g.prediction,s=14); plt.plot([0,100],[0,100],'k--'); plt.xlabel('Observed provisional target'); plt.ylabel('Predicted'); plt.title(best); plt.tight_layout(); plt.savefig(OUT/'figures/best_actual_vs_predicted.png',dpi=160); plt.close()
    resid=pd.DataFrame(pred); resid['error']=resid.prediction-resid.observed; plt.figure(figsize=(9,5)); resid.boxplot(column='error',by='model',rot=65); plt.suptitle(''); plt.ylabel('Residual (pp)'); plt.tight_layout(); plt.savefig(OUT/'figures/residuals.png',dpi=160); plt.close()
    audit={'rows':len(d),'train':len(tr),'validation':len(va),'corridors':d.corridor_id.value_counts().to_dict(),'validation_quarters':sorted(va.target_quarter.unique()),'common_key_count':len(keys),'duplicate_keys':int(d.duplicated(keys.columns.tolist()).sum()),'panel_sha256':sha(PANEL),'pairs_sha256':sha(PAIRS),'development_only':True,'final_protocol_untouched':True,'python':platform.python_version()}
    (OUT/'audit_and_manifest.json').write_text(json.dumps(audit,indent=2)); print(metrics.to_string(index=False)); print('\nCV rows:',len(cv))
if __name__=='__main__': main()
