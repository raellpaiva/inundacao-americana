#!/usr/bin/env python3
"""Gera o mapa interativo de suscetibilidade a inundação — Americana-SP.
Lê a tabela de modelagem (1.200 pontos) e as âncoras de alagamento,
e escreve um HTML standalone com Leaflet + OpenStreetMap."""
import json
import pandas as pd

BASE = "/home/hatch/workspace/projetos/inundacao-americana"
df = pd.read_csv(f"{BASE}/modelo/tabela_modelagem.csv")
anchors = json.load(open(f"{BASE}/expansao/ancoras_alagamento.json"))

points = []
for _, r in df.iterrows():
    points.append([
        round(float(r["latitude"]), 5),
        round(float(r["longitude"]), 5),
        str(r["risco"]),
        round(float(r["prob_inundacao"]), 3),
        str(r["ponto_id"]),
        round(float(r["altitude_m"]), 1),
        round(float(r["declividade_pct"]), 2),
        int(round(float(r["distancia_rio_m"]))),
        str(r["ancora_mais_proxima"]),
    ])

anchor_list = []
for name, v in anchors.items():
    anchor_list.append([v[0], v[1], name.split(",")[0]])

html = """<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Mapa de suscetibilidade a inundação — Americana-SP</title>
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<style>
  html,body{margin:0;padding:0;height:100%;font-family:system-ui,-apple-system,Segoe UI,Roboto,Arial,sans-serif}
  #map{height:100%;width:100%}
  .header{position:absolute;top:10px;left:10px;z-index:1000;background:#fff;
    padding:6px 10px;border-radius:8px;box-shadow:0 2px 8px rgba(0,0,0,.25);max-width:78%}
  .header h1{font-size:13px;margin:0;display:inline}
  .header p{font-size:11px;margin:2px 0 0;color:#444}
  .header button{border:0;background:none;font-size:15px;cursor:pointer;color:#666;float:right;margin-left:8px;padding:0 2px}
  .legend{background:#fff;padding:10px 12px;border-radius:8px;box-shadow:0 1px 6px rgba(0,0,0,.3);font-size:13px;line-height:1.7}
  .legend i{display:inline-block;width:12px;height:12px;border-radius:50%;margin-right:6px;vertical-align:-1px}
  .info-btn{position:absolute;bottom:12px;left:12px;z-index:1000;background:#fff;border:0;
    padding:7px 12px;border-radius:20px;font-size:12px;cursor:pointer;box-shadow:0 1px 6px rgba(0,0,0,.3)}
  .footer{position:absolute;bottom:52px;left:12px;z-index:1000;background:rgba(255,255,255,.95);
    padding:8px 12px;border-radius:8px;font-size:11px;color:#333;max-width:78%;box-shadow:0 1px 6px rgba(0,0,0,.25);display:none}
  .footer.open{display:block}
  .x-icon{font-size:18px;font-weight:900;color:#111;line-height:18px;text-shadow:0 0 3px #fff}
  .star-icon{font-size:22px;color:#1f78d1;line-height:22px;text-shadow:0 0 3px #fff}
</style>
</head>
<body>
<div id="map"></div>
<div class="header" id="hdr">
  <button onclick="document.getElementById('hdr').style.display='none'" aria-label="Fechar">✕</button>
  <h1>Mapa de suscetibilidade a inundação — Americana-SP</h1>
  <p>Modelo v1 (Random Forest) · 1.200 pontos · Toque num ponto para ver os detalhes</p>
</div>
<button class="info-btn" onclick="document.getElementById('ftr').classList.toggle('open')">Sobre os dados ⓘ</button>
<div class="footer" id="ftr">Fontes: SRTM/Terrarium (relevo), OpenStreetMap/Nominatim (rios e locais de alagamento), IBGE BDIA (solos), CHIRPS (chuva). Rótulo v1 por proximidade (800 m de locais de alagamento conhecidos / 500 m do Ribeirão Quilombo). <b>Não usar para decisões de moradia, obras ou evacuação.</b></div>
<script>
var POINTS = __POINTS__;
var ANCHORS = __ANCHORS__;
var map = L.map('map').setView([-22.739, -47.305], 13);
L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
  maxZoom: 19, attribution: '&copy; OpenStreetMap contributors'
}).addTo(map);
var COLORS = {baixo:'#2ca25f', medio:'#e6b800', alto:'#d73027'};
var NAMES = {baixo:'Risco baixo', medio:'Risco médio', alto:'Risco alto'};
var layers = {alto:L.layerGroup(), medio:L.layerGroup(), baixo:L.layerGroup()};
POINTS.forEach(function(p){
  var m = L.circleMarker([p[0], p[1]], {radius:5, color:'#fff', weight:1,
    fillColor: COLORS[p[2]] || '#999', fillOpacity:0.85});
  m.bindPopup('<b>'+p[4]+'</b><br>Risco: <b>'+NAMES[p[2]]+'</b><br>Probabilidade: '+(p[3]*100).toFixed(1)+'%<br>Altitude: '+p[5]+' m<br>Declividade: '+p[6]+'%<br>Distância ao rio: '+p[7]+' m<br>Local de alagamento mais próximo: '+p[8]);
  m.addTo(layers[p[2]]);
});
Object.keys(layers).forEach(function(k){ layers[k].addTo(map); });
var anchorLayer = L.layerGroup();
ANCHORS.forEach(function(a){
  var m = L.marker([a[0], a[1]], {icon: L.divIcon({className:'', html:'<span class="x-icon">✕</span>', iconSize:[18,18], iconAnchor:[9,9]})});
  m.bindPopup('<b>Local de alagamento conhecido</b><br>'+a[2]);
  m.addTo(anchorLayer);
});
var star = L.marker([-22.7338350, -47.3297808], {icon: L.divIcon({className:'', html:'<span class="star-icon">★</span>', iconSize:[22,22], iconAnchor:[11,11]})});
star.bindPopup('<b>Ribeirão Quilombo</b><br>Ponto de referência');
star.addTo(anchorLayer);
anchorLayer.addTo(map);
L.control.layers(null, {
  'Risco alto (61)': layers.alto,
  'Risco médio (49)': layers.medio,
  'Risco baixo (1.090)': layers.baixo,
  'Locais de alagamento conhecidos': anchorLayer
}, {collapsed:false}).addTo(map);
var legend = L.control({position:'bottomright'});
legend.onAdd = function(){
  var d = L.DomUtil.create('div','legend');
  d.innerHTML = '<b>Suscetibilidade</b><br>'
    + '<i style="background:#d73027"></i>Risco alto (61)<br>'
    + '<i style="background:#e6b800"></i>Risco médio (49)<br>'
    + '<i style="background:#2ca25f"></i>Risco baixo (1.090)<br>'
    + '✕ Local de alagamento conhecido<br>★ Ribeirão Quilombo';
  return d;
};
legend.addTo(map);
</script>
</body>
</html>
"""
html = html.replace("__POINTS__", json.dumps(points))
html = html.replace("__ANCHORS__", json.dumps(anchor_list))
out = f"{BASE}/mapa-interativo.html"
open(out, "w", encoding="utf-8").write(html)
print("OK:", out, "| pontos:", len(points), "| âncoras:", len(anchor_list))
