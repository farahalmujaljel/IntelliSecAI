"""Attach authoritative segment weather points and export GIS annotation layers."""
from pathlib import Path
import pandas as pd
import pyogrio
import json

ROOT=Path(__file__).resolve().parents[1]
out=ROOT/'outputs/review/target_validation_provisional/annotation_ready'
sites=pd.read_csv(out/'stratified_candidate_sites.csv',dtype=str)
pts=pyogrio.read_dataframe(ROOT/'data/processed/geometry.gpkg',layer='weather_request_points')[['corridor_id','segment_id','requested_longitude','requested_latitude','geometry']]
sites=sites.drop(columns=[c for c in ['coordinates','longitude','latitude','crs'] if c in sites])
sites=sites.merge(pts,on=['corridor_id','segment_id'],how='left',validate='many_to_one')
sites['longitude']=sites.requested_longitude
sites['latitude']=sites.requested_latitude
sites['crs']='EPSG:4326'
sites['candidate_geometry']='segment_weather_request_point'
sites.to_csv(out/'candidate_sites_georeferenced.csv',index=False)
features=[]
for _,r in sites.iterrows():
    props={k:r[k] for k in ['reference_id','corridor_id','segment_id','quarter','stratum','processing_flag']}
    features.append({'type':'Feature','properties':props,'geometry':{'type':'Point','coordinates':[float(r.longitude),float(r.latitude)]}})
(out/'candidate_sites.geojson').write_text(json.dumps({'type':'FeatureCollection','features':features},indent=2))
kml=['<?xml version="1.0" encoding="UTF-8"?><kml xmlns="http://www.opengis.net/kml/2.2"><Document>']
for f in features:
    p=f['properties']; lon,lat=f['geometry']['coordinates']; name=p['reference_id']
    kml.append(f"<Placemark><name>{name}</name><description>{p['corridor_id']} {p['segment_id']} {p['quarter']} {p['stratum']}</description><Point><coordinates>{lon},{lat},0</coordinates></Point></Placemark>")
kml.append('</Document></kml>'); (out/'candidate_sites.kml').write_text(''.join(kml))
print('materialized',len(sites),'sites; missing coordinates',int(sites.geometry.isna().sum()))
