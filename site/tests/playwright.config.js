// Configuração do Playwright para o teste de fumaça (smoke.spec.js).
// Sobe o site estático em http://localhost:8123 com python http.server.
const { defineConfig } = require('@playwright/test');

// Em ambientes com proxy de saída (como este sandbox), o Chromium precisa
// do proxy configurado explicitamente para alcançar ViaCEP/Nominatim.
// As credenciais vêm das variáveis de ambiente (HTTPS_PROXY), nunca
// ficam escritas neste arquivo.
function proxyFromEnv() {
  const raw = process.env.HTTPS_PROXY || process.env.https_proxy || '';
  if (!raw) { return undefined; }
  try {
    const u = new URL(raw);
    return {
      server: `${u.protocol}//${u.host}`,
      username: decodeURIComponent(u.username || ''),
      password: decodeURIComponent(u.password || ''),
      bypass: 'localhost,127.0.0.1',
    };
  } catch (e) { return undefined; }
}

module.exports = defineConfig({
  testDir: '.',
  timeout: 90000,
  workers: 1, // em série: o Nominatim aceita no máximo 1 req/s
  use: {
    baseURL: 'http://localhost:8123',
    proxy: proxyFromEnv(),
  },
  webServer: {
    command: 'python3 -m http.server 8123 --directory ..',
    url: 'http://localhost:8123/index.html',
    reuseExistingServer: true,
    timeout: 15000,
  },
});
