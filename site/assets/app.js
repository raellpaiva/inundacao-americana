/* Mapa de risco de inundação de Americana-SP — site estático, sem build.
   Dados em assets/data.js (gerado de modelo/tabela_modelagem.csv).
   Ponto: [lat, lon, risco(0=baixo,1=medio,2=alto), prob, id, altitude_m,
           declividade_pct, distancia_rio_m, distancia_ancora_m, indice_ancora] */
(function () {
  'use strict';
  var D = window.SITE_DATA;
  var POINTS = D.points;
  var ANCHORS = D.anchors;
  var QUILOMBO = D.meta.quilombo;
  var CENTRO_CIVICO = D.meta.centroCivico; // Paço Municipal, Av. Brasil
  var RISK_NAME = ['baixo', 'médio', 'alto'];
  var RISK_LABEL = ['Risco baixo', 'Risco médio', 'Risco alto'];
  var COLORS = { 0: '#2ca25f', 1: '#e6b800', 2: '#d73027' };
  var BOUNDS = { latMin: -22.81, latMax: -22.68, lonMin: -47.42, lonMax: -47.19 };

  function $(id) { return document.getElementById(id); }
  function esc(s) {
    return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;')
      .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }
  function haversine(lat1, lon1, lat2, lon2) {
    var R = 6371000;
    var p1 = lat1 * Math.PI / 180, p2 = lat2 * Math.PI / 180;
    var dphi = (lat2 - lat1) * Math.PI / 180;
    var dl = (lon2 - lon1) * Math.PI / 180;
    var a = Math.sin(dphi / 2) * Math.sin(dphi / 2) +
      Math.cos(p1) * Math.cos(p2) * Math.sin(dl / 2) * Math.sin(dl / 2);
    return 2 * R * Math.asin(Math.sqrt(a));
  }
  function norm(s) {
    return String(s).toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');
  }
  function nearestPoint(lat, lon) {
    var best = null, bestD = Infinity;
    for (var i = 0; i < POINTS.length; i++) {
      var p = POINTS[i];
      var d = haversine(lat, lon, p[0], p[1]);
      if (d < bestD) { bestD = d; best = p; }
    }
    return { point: best, dist: bestD };
  }
  function insideAmericana(lat, lon) {
    return lat >= BOUNDS.latMin && lat <= BOUNDS.latMax &&
      lon >= BOUNDS.lonMin && lon <= BOUNDS.lonMax;
  }

  /* ---------- Mapa ---------- */
  var map = L.map('map').setView([-22.745, -47.33], 13);
  L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
    maxZoom: 18,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
  }).addTo(map);

  var layers = { 2: L.layerGroup(), 1: L.layerGroup(), 0: L.layerGroup() };
  POINTS.forEach(function (p) {
    var m = L.circleMarker([p[0], p[1]], {
      radius: 5, color: '#fff', weight: 1,
      fillColor: COLORS[p[2]], fillOpacity: 0.85
    });
    m.bindPopup('<b>' + esc(p[4]) + '</b><br>Risco: <b>' + RISK_LABEL[p[2]] + '</b>' +
      '<br>Probabilidade: ' + (p[3] * 100).toFixed(1) + '%' +
      '<br>Altitude: ' + p[5] + ' m<br>Declividade: ' + p[6] + '%' +
      '<br>Distância ao rio: ' + p[7].toLocaleString('pt-BR') + ' m' +
      '<br>Local de alagamento mais próximo: ' + esc(ANCHORS[p[9]][2]));
    m.addTo(layers[p[2]]);
  });
  Object.keys(layers).forEach(function (k) { layers[k].addTo(map); });

  var anchorLayer = L.layerGroup();
  ANCHORS.forEach(function (a) {
    var m = L.marker([a[0], a[1]], {
      icon: L.divIcon({ className: '', html: '<span class="x-icon">✕</span>', iconSize: [18, 18], iconAnchor: [9, 9] })
    });
    m.bindPopup('<b>Local de alagamento conhecido</b><br>' + esc(a[2]));
    m.addTo(anchorLayer);
  });
  var star = L.marker(QUILOMBO, {
    icon: L.divIcon({ className: '', html: '<span class="star-icon">★</span>', iconSize: [22, 22], iconAnchor: [11, 11] })
  });
  star.bindPopup('<b>Ribeirão Quilombo</b><br>Ponto de referência');
  star.addTo(anchorLayer);
  anchorLayer.addTo(map);

  var legend = L.control({ position: 'bottomright' });
  legend.onAdd = function () {
    var d = L.DomUtil.create('div', 'legend');
    d.innerHTML = '<b>Suscetibilidade</b><br>' +
      '<i style="background:#d73027"></i>Risco alto (60)<br>' +
      '<i style="background:#e6b800"></i>Risco médio (53)<br>' +
      '<i style="background:#2ca25f"></i>Risco baixo (1.087)<br>' +
      '✕ Local de alagamento conhecido<br>★ Ribeirão Quilombo';
    return d;
  };
  legend.addTo(map);

  // Filtros por classe de risco
  var filterBoxes = document.querySelectorAll('#filtros input[type="checkbox"]');
  filterBoxes.forEach(function (box) {
    box.addEventListener('change', function () {
      var key = box.getAttribute('data-layer');
      var layer = key === 'ancoras' ? anchorLayer : layers[parseInt({ alto: 2, medio: 1, baixo: 0 }[key], 10)];
      if (box.checked) { layer.addTo(map); } else { map.removeLayer(layer); }
    });
  });

  // Lista dos pontos de risco alto e médio
  (function renderHighMedList() {
    var rows = POINTS.filter(function (p) { return p[2] >= 1; })
      .sort(function (a, b) { return b[3] - a[3]; });
    var html = '<table><tr><th>Ponto</th><th>Risco</th><th>Prob.</th><th>Local mais próximo</th></tr>';
    rows.forEach(function (p) {
      html += '<tr><td><span class="dot" style="background:' + COLORS[p[2]] + '"></span>' + esc(p[4]) + '</td>' +
        '<td>' + RISK_LABEL[p[2]] + '</td><td>' + (p[3] * 100).toFixed(0) + '%</td>' +
        '<td>' + esc(ANCHORS[p[9]][2]) + '</td></tr>';
    });
    html += '</table>';
    $('lista-pontos-conteudo').innerHTML = html;
  })();

  /* ---------- Eventos ---------- */
  (function renderEvents() {
    var html = '';
    D.events.forEach(function (e) {
      html += '<article class="evento"><h3>' + esc(e.date) + '</h3>' +
        '<p class="meta">' + esc(e.period) + (e.rain24 ? ' · Chuva em 24 h: ' + esc(e.rain24) + ' mm' : '') +
        (e.rain48 ? ' · 48 h: ' + esc(e.rain48) + ' mm' : '') + '</p>' +
        '<p><strong>Locais:</strong> ' + esc(e.places) + '</p>' +
        '<p>' + esc(e.desc) + '</p>' +
        '<p class="fonte">Fonte: <a href="' + esc(e.url) + '" target="_blank" rel="noopener">' + esc(e.source) + '</a></p>' +
        '</article>';
    });
    $('lista-eventos').innerHTML = html;
  })();

  /* ---------- Consulta por endereço / CEP ---------- */
  var searchMarker = null;
  function showResult(lat, lon, label) {
    var r = nearestPoint(lat, lon);
    var p = r.point;
    var ancora = ANCHORS[p[9]];
    var el = $('resultado');
    var cls = 'resultado risco-' + RISK_NAME[p[2]];
    var html = '<h3>' + esc(label) + '</h3>' +
      '<span class="badge ' + RISK_NAME[p[2]] + '">' + RISK_LABEL[p[2]] + '</span> ' +
      '<span class="prob">' + (p[3] * 100).toFixed(0) + '%</span>' +
      '<dl>' +
      '<dt>Ponto avaliado</dt><dd>' + esc(p[4]) + ' — a ' + Math.round(r.dist) + ' m do local buscado</dd>' +
      '<dt>Altitude</dt><dd>' + p[5] + ' m</dd>' +
      '<dt>Declividade</dt><dd>' + p[6] + '%</dd>' +
      '<dt>Distância ao rio</dt><dd>' + p[7].toLocaleString('pt-BR') + ' m</dd>' +
      '<dt>Alagamento mais próximo</dt><dd>' + esc(ancora[2]) + ' — a ' + p[8].toLocaleString('pt-BR') + ' m do ponto</dd>' +
      '</dl>';
    if (!insideAmericana(lat, lon)) {
      html += '<p class="aviso">Este local fica fora de Americana — o ponto mais próximo da grade pode não representar bem esse endereço.</p>';
    }
    el.className = cls;
    el.innerHTML = html;
    el.hidden = false;

    if (searchMarker) { map.removeLayer(searchMarker); }
    searchMarker = L.marker([lat, lon]).addTo(map);
    searchMarker.bindPopup('<b>' + esc(label) + '</b><br>' + RISK_LABEL[p[2]] + ' — ' + (p[3] * 100).toFixed(0) + '%').openPopup();
    map.setView([lat, lon], 14);
    el.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }
  function showError(msg) {
    var el = $('resultado');
    el.className = 'resultado';
    el.innerHTML = '<p class="erro">' + esc(msg) + '</p>';
    el.hidden = false;
  }

  function geocodeNominatim(q) {
    var url = 'https://nominatim.openstreetmap.org/search?format=json&limit=1&countrycodes=br&q=' +
      encodeURIComponent(q);
    return fetch(url, { headers: { 'Accept': 'application/json' } })
      .then(function (resp) { return resp.json(); })
      .then(function (data) {
        if (!data || !data.length) { return null; }
        return { lat: parseFloat(data[0].lat), lon: parseFloat(data[0].lon), label: data[0].display_name };
      });
  }

  function consultar(texto) {
    var q = texto.trim();
    if (!q) { return; }
    var el = $('resultado');
    el.className = 'resultado';
    el.innerHTML = '<p>Consultando…</p>';
    el.hidden = false;

    // Desvio do Centro Cívico: o Nominatim devolve o ponto errado (Jardim Colina).
    // O Centro Cívico de verdade é o Paço Municipal, na Av. Brasil.
    if (norm(q).indexOf('centro civico') !== -1) {
      showResult(CENTRO_CIVICO[0], CENTRO_CIVICO[1], 'Centro Cívico — Paço Municipal, Av. Brasil');
      return;
    }

    var cep = q.replace(/\D/g, '');
    var isCep = /^\d{8}$/.test(cep);
    var chain = Promise.resolve(null);

    if (isCep) {
      // CEP: ViaCEP resolve o endereço, depois geocodifica.
      chain = fetch('https://viacep.com.br/ws/' + cep + '/json/')
        .then(function (resp) { return resp.json(); })
        .then(function (data) {
          if (data.erro) { return null; }
          var addr = [data.logradouro, data.bairro, data.localidade, data.uf].filter(Boolean).join(', ');
          return geocodeNominatim(addr);
        })
        .catch(function () { return null; });
    }

    chain.then(function (res) {
      if (res) { return res; }
      return geocodeNominatim(q + (norm(q).indexOf('americana') === -1 ? ', Americana, SP' : ''));
    }).then(function (res) {
      if (!res) {
        showError('Não encontrei esse endereço. Tente com a rua e o bairro, ou com o CEP (ex.: 13478-779).');
        return;
      }
      showResult(res.lat, res.lon, res.label.split(',').slice(0, 2).join(','));
    }).catch(function () {
      showError('Não consegui consultar agora — verifique a conexão e tente novamente.');
    });
  }

  $('form-consulta').addEventListener('submit', function (ev) {
    ev.preventDefault();
    consultar($('input-consulta').value);
  });
  document.querySelectorAll('.exemplo').forEach(function (btn) {
    btn.addEventListener('click', function () {
      $('input-consulta').value = btn.getAttribute('data-q');
      consultar(btn.getAttribute('data-q'));
    });
  });

  /* ---------- Geolocalização: "Usar minha localização" ---------- */
  var btnLoc = $('btn-localizacao');
  if (btnLoc) {
    btnLoc.addEventListener('click', function () {
      if (!('geolocation' in navigator)) {
        showError('Ative a localização do navegador para usar este recurso.');
        return;
      }
      btnLoc.disabled = true;
      btnLoc.textContent = 'Localizando…';
      navigator.geolocation.getCurrentPosition(function (pos) {
        btnLoc.disabled = false;
        btnLoc.textContent = '⌖ Usar minha localização';
        showResult(pos.coords.latitude, pos.coords.longitude, 'Minha localização');
      }, function () {
        btnLoc.disabled = false;
        btnLoc.textContent = '⌖ Usar minha localização';
        showError('Ative a localização do navegador para usar este recurso.');
      }, { enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 });
    });
  }
})();
