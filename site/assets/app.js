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
  // "Baixa suscetibilidade" (nunca "seguro"): o modelo estima suscetibilidade,
  // não garante segurança de nenhum local.
  var RISK_LABEL = ['Baixa suscetibilidade', 'Risco médio', 'Risco alto'];
  var COLORS = { 0: '#2ca25f', 1: '#e6b800', 2: '#d73027' };
  var BOUNDS = { latMin: -22.81, latMax: -22.68, lonMin: -47.42, lonMax: -47.19 };
  // Polígono do município (IBGE, malha 3501608), embutido em data.js como
  // meta.poligonoAmericana ([lat, lon], 183 vértices). Sem ele, volta o retângulo.
  var POLYGON = D.meta.poligonoAmericana || null;
  // Cortes de probabilidade entre as classes (de meta.cortes, se existir;
  // senão os cortes observados na tabela v1: baixo<=0.33, médio<=0.66).
  var CORTES = D.meta.cortes || { medio: 0.33, alto: 0.66 };
  function classFromProb(prob) {
    if (prob >= CORTES.alto) { return 2; }
    if (prob >= CORTES.medio) { return 1; }
    return 0;
  }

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
  function nearestPoints(lat, lon, k) {
    var scored = POINTS.map(function (p) {
      return { point: p, dist: haversine(lat, lon, p[0], p[1]) };
    });
    scored.sort(function (a, b) { return a.dist - b.dist; });
    return scored.slice(0, k);
  }
  // Interpolação IDW (inverso do quadrado da distância) da probabilidade
  // a partir dos 4 pontos vizinhos mais próximos. Se o endereço cair em
  // cima de um ponto da grade, vale a probabilidade desse ponto.
  function idwEstimate(lat, lon) {
    var near = nearestPoints(lat, lon, 4);
    var exact = near.filter(function (n) { return n.dist < 1; });
    if (exact.length) {
      return { prob: exact[0].point[3], nearest: near[0], neighbors: near };
    }
    var wSum = 0, pSum = 0;
    near.forEach(function (n) {
      var w = 1 / (n.dist * n.dist);
      wSum += w;
      pSum += w * n.point[3];
    });
    return { prob: pSum / wSum, nearest: near[0], neighbors: near };
  }
  function pointInPolygon(lat, lon, poly) {
    // Ray casting; polígono em [lat, lon].
    var inside = false;
    for (var i = 0, j = poly.length - 1; i < poly.length; j = i++) {
      var xi = poly[i][1], yi = poly[i][0];
      var xj = poly[j][1], yj = poly[j][0];
      if (((yi > lat) !== (yj > lat)) &&
          (lon < (xj - xi) * (lat - yi) / (yj - yi) + xi)) {
        inside = !inside;
      }
    }
    return inside;
  }
  function insideAmericana(lat, lon) {
    if (POLYGON && POLYGON.length >= 3) { return pointInPolygon(lat, lon, POLYGON); }
    return lat >= BOUNDS.latMin && lat <= BOUNDS.latMax &&
      lon >= BOUNDS.lonMin && lon <= BOUNDS.lonMax;
  }

  function fmt(n) { return Number(n).toLocaleString('pt-BR'); }

  /* ---------- Números dinâmicos (de SITE_DATA.meta, nunca fixos) ---------- */
  (function fillDynamicNumbers() {
    var meta = D.meta;
    document.querySelectorAll('[data-count]').forEach(function (el) {
      var key = el.getAttribute('data-count');
      if (meta[key] != null) { el.textContent = fmt(meta[key]); }
    });
    var nota = document.getElementById('nota-pontos');
    if (nota) {
      nota.textContent = 'O mapa tem ' + fmt(meta.points) +
        ' pontos avaliados em Americana. Toque num ponto para ver os detalhes.';
    }
    var desc = document.getElementById('mapa-descricao');
    if (desc) {
      desc.textContent = 'O mapa mostra ' + fmt(meta.points) + ' pontos avaliados em Americana: ' +
        fmt(meta.alto) + ' de alta suscetibilidade, ' + fmt(meta.medio) + ' de média suscetibilidade e ' +
        fmt(meta.baixo) + ' de baixa suscetibilidade, além de ' + fmt(D.anchors.length) +
        ' locais onde já houve alagamento registrado e o ponto de referência do Ribeirão Quilombo.';
    }
  })();
  var map = L.map('map', { preferCanvas: true }).setView([-22.745, -47.33], 13);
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
      '<i style="background:#d73027"></i>Risco alto (' + fmt(D.meta.alto) + ')<br>' +
      '<i style="background:#e6b800"></i>Risco médio (' + fmt(D.meta.medio) + ')<br>' +
      '<i style="background:#2ca25f"></i>Baixa suscetibilidade (' + fmt(D.meta.baixo) + ')<br>' +
      '✕ Local de alagamento conhecido (' + fmt(D.anchors.length) + ')<br>★ Ribeirão Quilombo';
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

  /* ---------- Consulta por endereço / CEP ---------- */
  var searchMarker = null;
  function showResult(lat, lon, label) {
    var est = idwEstimate(lat, lon);
    var p = est.nearest.point;
    var r = est.nearest.dist;
    var cls = classFromProb(est.prob);
    var ancora = ANCHORS[p[9]];
    var el = $('resultado');
    var html = '<h3>' + esc(label) + '</h3>' +
      '<span class="badge ' + RISK_NAME[cls] + '">' + RISK_LABEL[cls] + '</span> ' +
      '<span class="prob">' + (est.prob * 100).toFixed(0) + '%</span>' +
      '<p class="metodo-resultado">Estimativa interpolada dos 4 pontos vizinhos mais próximos da grade.</p>' +
      '<dl>' +
      '<dt>Ponto avaliado mais próximo</dt><dd>' + esc(p[4]) + ' — a ' + Math.round(r) + ' m do local buscado (probabilidade dele: ' + (p[3] * 100).toFixed(0) + '%)</dd>' +
      '<dt>Altitude</dt><dd>' + p[5] + ' m</dd>' +
      '<dt>Declividade</dt><dd>' + p[6] + '%</dd>' +
      '<dt>Distância ao rio</dt><dd>' + p[7].toLocaleString('pt-BR') + ' m</dd>' +
      '<dt>Alagamento mais próximo</dt><dd>' + esc(ancora[2]) + ' — a ' + p[8].toLocaleString('pt-BR') + ' m do ponto</dd>' +
      '</dl>';
    if (r > 500) {
      html += '<p class="aviso">Este endereço está a ' + Math.round(r) + ' m do ponto avaliado mais próximo — longe da grade — por isso o resultado é menos confiável.</p>';
    }
    if (!insideAmericana(lat, lon)) {
      html += '<p class="aviso">Este local fica fora de Americana — o ponto mais próximo da grade pode não representar bem esse endereço.</p>';
    }
    // Aviso de segurança DENTRO do cartão, em todo resultado (qualquer classe):
    // o modelo estima suscetibilidade e não garante segurança de nenhum local.
    html += '<p class="aviso-seguranca">Baseado em proximidade a alagamentos registrados e características do terreno. ' +
      'Isso não garante segurança: em chuva forte, evite áreas alagadas e siga as orientações da Defesa Civil. ' +
      'Emergência: <strong>199</strong> (Defesa Civil) · <strong>193</strong> (Bombeiros).</p>';
    el.className = 'resultado risco-' + RISK_NAME[cls];
    el.innerHTML = html;
    el.hidden = false;
    el.focus();

    if (searchMarker) { map.removeLayer(searchMarker); }
    searchMarker = L.marker([lat, lon], {
      icon: L.divIcon({ className: '', html: '<span class="search-marker"></span>', iconSize: [18, 18], iconAnchor: [9, 9] })
    }).addTo(map);
    searchMarker.bindPopup('<b>' + esc(label) + '</b><br>' + RISK_LABEL[cls] + ' — ' + (est.prob * 100).toFixed(0) + '%').openPopup();
    map.setView([lat, lon], 14);
    el.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }
  function showError(msg) {
    var el = $('resultado');
    el.className = 'resultado';
    el.innerHTML = '<p class="erro">' + esc(msg) + '</p>';
    el.hidden = false;
    el.focus();
  }

  /* ---------- Cache de geocodificação (localStorage, 7 dias) ---------- */
  var GEO_CACHE_KEY = 'inundacao-americana-geocache-v1';
  var GEO_CACHE_TTL_MS = 7 * 24 * 60 * 60 * 1000;
  function cacheKey(texto) {
    return norm(texto).replace(/\s+/g, ' ').trim();
  }
  function cacheGet(texto) {
    try {
      var all = JSON.parse(localStorage.getItem(GEO_CACHE_KEY) || '{}');
      var entry = all[cacheKey(texto)];
      if (!entry) { return null; }
      if (Date.now() - entry.ts > GEO_CACHE_TTL_MS) { return null; }
      return { lat: entry.lat, lon: entry.lon, label: entry.label };
    } catch (e) { return null; }
  }
  function cacheSet(texto, res) {
    try {
      var all = JSON.parse(localStorage.getItem(GEO_CACHE_KEY) || '{}');
      all[cacheKey(texto)] = { lat: res.lat, lon: res.lon, label: res.label, ts: Date.now() };
      localStorage.setItem(GEO_CACHE_KEY, JSON.stringify(all));
    } catch (e) { /* armazenamento indisponível: segue sem cache */ }
  }

  /* ---------- Limite de taxa do Nominatim: no máximo 1 req/s ---------- */
  var nominatimQueue = Promise.resolve();
  var lastNominatimCall = 0;
  function nominatimFetch(url) {
    nominatimQueue = nominatimQueue.then(function () {
      var wait = Math.max(0, 1000 - (Date.now() - lastNominatimCall));
      return new Promise(function (resolve) { setTimeout(resolve, wait); });
    }).then(function () {
      lastNominatimCall = Date.now();
      return fetch(url, { headers: { 'Accept': 'application/json' } });
    });
    return nominatimQueue;
  }

  var sawNetworkError = false;
  function geocodeNominatim(q, structured) {
    if (navigator.onLine === false) {
      sawNetworkError = true;
      return Promise.reject(new Error('offline'));
    }
    var url = 'https://nominatim.openstreetmap.org/search?format=json&limit=1&countrycodes=br&' +
      (structured ? structured : 'q=' + encodeURIComponent(q));
    return nominatimFetch(url)
      .then(function (resp) {
        if (!resp.ok) {
          // Ex.: 429 (limite de taxa) — não é "endereço não encontrado".
          throw new Error('http:' + resp.status);
        }
        return resp.json();
      })
      .then(function (data) {
        if (!data || !data.length) { return null; }
        return { lat: parseFloat(data[0].lat), lon: parseFloat(data[0].lon), label: data[0].display_name };
      })
      .catch(function (err) {
        if (err && (err.message === 'offline' || err.message.indexOf('http:') === 0)) { throw err; }
        // Falha de rede (sem internet, DNS, etc.): não é "não encontrado".
        sawNetworkError = true;
        throw new Error('offline');
      });
  }

  // Tenta várias formas de geocodificar, em ordem, até uma dar resultado.
  function geocodeFirst(attempts) {
    var chain = Promise.resolve(null);
    attempts.forEach(function (fn) {
      chain = chain.then(function (res) { return res || fn(); });
    });
    return chain;
  }

  var consultaEmAndamento = false;
  var btnConsultar = document.querySelector('#form-consulta button[type="submit"]');
  function setConsultando(ativo) {
    consultaEmAndamento = ativo;
    if (btnConsultar) { btnConsultar.disabled = ativo; }
  }

  function consultar(texto) {
    var q = texto.trim();
    if (!q) { return; }
    // Debounce: ignora submissões repetidas enquanto uma consulta roda.
    if (consultaEmAndamento) { return; }
    setConsultando(true);
    sawNetworkError = false;
    var el = $('resultado');
    el.className = 'resultado';
    el.innerHTML = '<p>Consultando…</p>';
    el.hidden = false;

    // Desvio do Centro Cívico: o Nominatim devolve o ponto errado (Jardim Colina).
    // O Centro Cívico de verdade é o Paço Municipal, na Av. Brasil.
    if (norm(q).indexOf('centro civico') !== -1) {
      showResult(CENTRO_CIVICO[0], CENTRO_CIVICO[1], 'Centro Cívico — Paço Municipal, Av. Brasil');
      setConsultando(false);
      return;
    }

    // Cache: consultas iguais (texto normalizado) reuse o resultado por 7 dias.
    var cached = cacheGet(q);
    if (cached) {
      showResult(cached.lat, cached.lon, cached.label.split(',').slice(0, 2).join(','));
      setConsultando(false);
      return;
    }

    var cep = q.replace(/\D/g, '');
    var isCep = /^\d{8}$/.test(cep);
    var chain = Promise.resolve(null);

    if (isCep) {
      // CEP: ViaCEP resolve o endereço; o Nominatim nem sempre acha a rua
      // com o bairro no meio (ex.: "Rua Valência, Jardim Bertoni" não retorna
      // nada), então tentamos sem o bairro e de forma estruturada.
      chain = fetch('https://viacep.com.br/ws/' + cep + '/json/')
        .then(function (resp) { return resp.json(); })
        .then(function (data) {
          if (data.erro) { return null; }
          var city = [data.localidade, data.uf].filter(Boolean).join(', ');
          if (!data.logradouro) { return geocodeNominatim(city); }
          var streetLabel = data.logradouro + (data.bairro ? ', ' + data.bairro : '');
          return geocodeFirst([
            function () {
              return geocodeNominatim(null, 'street=' + encodeURIComponent(data.logradouro) +
                '&city=' + encodeURIComponent(data.localidade) +
                '&state=' + encodeURIComponent(data.uf) + '&country=BR');
            },
            function () { return geocodeNominatim(data.logradouro + ', ' + city); },
            function () { return geocodeNominatim(streetLabel + ', ' + city); }
          ]).then(function (res) {
            if (res) { return res; }
            // Último recurso: centro da cidade, avisando que é aproximado.
            return geocodeNominatim(city).then(function (c) {
              if (!c) { return null; }
              c.label = streetLabel + ' — aproximado (centro de ' + data.localidade + ')';
              return c;
            });
          });
        })
        .catch(function () { return null; });
    }

    chain.then(function (res) {
      if (res) { return res; }
      var base = q + (norm(q).indexOf('americana') === -1 ? ', Americana, SP' : '');
      return geocodeNominatim(base).then(function (r) {
        if (r) { return r; }
        // Se a busca tem um trecho no meio (bairro), tenta sem ele:
        // "Rua, Bairro, Cidade" -> "Rua, Cidade".
        var parts = base.split(',').map(function (s) { return s.trim(); }).filter(Boolean);
        if (parts.length > 2) {
          return geocodeNominatim(parts[0] + ', ' + parts.slice(2).join(', '));
        }
        return null;
      });
    }).then(function (res) {
      if (!res) {
        if (sawNetworkError || navigator.onLine === false) {
          showError('Sem conexão com a internet. Verifique a conexão e tente novamente.');
        } else {
          showError('Não encontrei esse endereço. Tente com a rua e o bairro, ou com o CEP (ex.: 13478-779).');
        }
        return;
      }
      cacheSet(q, res);
      showResult(res.lat, res.lon, res.label.split(',').slice(0, 2).join(','));
    }).catch(function (err) {
      if (err && err.message === 'offline') {
        showError('Sem conexão com a internet. Verifique a conexão e tente novamente.');
      } else if (err && err.message === 'http:429') {
        showError('Muitas consultas em pouco tempo. Aguarde um pouco e tente novamente.');
      } else if (err && err.message && err.message.indexOf('http:') === 0) {
        showError('O serviço de localização respondeu com erro. Tente novamente em instantes.');
      } else {
        showError('Não consegui consultar agora — verifique a conexão e tente novamente.');
      }
    }).then(function () { setConsultando(false); });
  }

  /* ---------- Alternar CEP / Rua (só muda o teclado e o exemplo) ---------- */
  var toggleBtns = document.querySelectorAll('.toggle-modo');
  var inputConsulta = $('input-consulta');
  var rotuloConsulta = $('rotulo-consulta');
  function setModo(modo) {
    toggleBtns.forEach(function (b) {
      var ativo = b.getAttribute('data-modo') === modo;
      b.classList.toggle('ativo', ativo);
      b.setAttribute('aria-pressed', ativo ? 'true' : 'false');
    });
    if (modo === 'cep') {
      inputConsulta.setAttribute('inputmode', 'numeric');
      inputConsulta.setAttribute('placeholder', '00000-000');
      rotuloConsulta.textContent = 'Digite o CEP';
    } else {
      inputConsulta.setAttribute('inputmode', 'text');
      inputConsulta.setAttribute('placeholder', 'Ex.: Rua Valência, Jardim Bertoni');
      rotuloConsulta.textContent = 'Digite a rua e o bairro';
    }
  }
  toggleBtns.forEach(function (btn) {
    btn.addEventListener('click', function () {
      setModo(btn.getAttribute('data-modo'));
      inputConsulta.focus();
    });
  });

  $('form-consulta').addEventListener('submit', function (ev) {
    ev.preventDefault();
    consultar($('input-consulta').value);
  });
  document.querySelectorAll('.exemplo').forEach(function (btn) {
    btn.addEventListener('click', function () {
      setModo('rua');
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
      }, function (err) {
        btnLoc.disabled = false;
        btnLoc.textContent = '⌖ Usar minha localização';
        if (err && err.code === 1) {
          showError('Você negou o acesso à localização. Para usar este recurso, libere a permissão de localização do navegador e tente de novo — ou consulte pelo CEP ou pela rua.');
        } else if (err && err.code === 3) {
          showError('A localização demorou demais para responder. Tente novamente.');
        } else {
          showError('Não foi possível determinar sua localização agora. Tente com o CEP ou com a rua.');
        }
      }, { enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 });
    });
  }
})();
