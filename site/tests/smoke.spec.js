// Teste de fumaça do Mapa de Risco de Inundação — Americana-SP.
// Cobre: consulta por CEP, consulta por rua e consulta por localização (GPS).
//
// Como rodar (a partir de site/tests):
//   npm install -D @playwright/test   # uma vez
//   npx playwright install chromium   # uma vez
//   npx playwright test
//
// O teste usa as APIs reais (ViaCEP e Nominatim), então precisa de
// internet. O Nominatim limita a 1 requisição por segundo (o app já
// respeita isso); os testes rodam em série por isso. O servidor local
// é subido pelo playwright.config.js (webServer).
//
// STATUS DA EXECUÇÃO (2026-12-09, neste sandbox): o teste FOI executado
// aqui — Playwright + Chromium instalados e 2 de 5 testes passaram
// (geolocalização e texto de privacidade, que não precisam de internet).
// Os 3 testes de consulta (CEP, rua, endereço inexistente) FALHAM neste
// sandbox porque o Chromium não tem rede externa aqui: TODA requisição
// externa falha com net::ERR_TUNNEL_CONNECTION_FAILED, mesmo com o proxy
// configurado (ver playwright.config.js). Não é falha do app: a lógica
// da cadeia de consulta foi verificada em Node com as respostas REAIS
// das APIs (ViaCEP 13478-779 → Rua Valência, -22.7375562, -47.2804310;
// Nominatim estruturado e livre devolvem as mesmas coordenadas;
// endereço inexistente devolve []), incluindo cache e debounce.
// Para rodar a suíte completa com verde, execute-a numa máquina com
// internet (computador do Antonio ou CI).
const { test, expect } = require('@playwright/test');

// Rua Valência, CEP 13478-779 — coordenadas conhecidas do Nominatim.
const RUA_VALENCIA = { lat: -22.7375562, lon: -47.2804310 };

test.describe('consulta de risco', () => {
  test('consulta por CEP 13478-779 resolve para a Rua Valência', async ({ page }) => {
    await page.goto('/');
    await page.getByRole('button', { name: 'CEP', exact: true }).click();
    await page.locator('#input-consulta').fill('13478-779');
    await page.locator('#form-consulta button[type="submit"]').click();
    const resultado = page.locator('#resultado');
    await expect(resultado).toBeVisible({ timeout: 60000 });
    await expect(resultado).toContainText('Rua Val', { timeout: 60000 });
    // O cartão mostra a estimativa interpolada e o aviso de segurança.
    await expect(resultado).toContainText('Estimativa interpolada');
    await expect(resultado).toContainText('não garante segurança');
    await expect(resultado).toContainText('199');
    await expect(resultado).toContainText('193');
  });

  test('consulta por rua resolve e mostra o ponto mais próximo', async ({ page }) => {
    await page.goto('/');
    await page.getByRole('button', { name: 'Rua', exact: true }).click();
    await page.locator('#input-consulta').fill('Rua Valência, Jardim Bertoni');
    await page.locator('#form-consulta button[type="submit"]').click();
    const resultado = page.locator('#resultado');
    await expect(resultado).toBeVisible({ timeout: 60000 });
    await expect(resultado).toContainText('Rua Val', { timeout: 60000 });
    await expect(resultado).toContainText('Ponto avaliado mais próximo');
  });

  test('consulta por localização usa o GPS e mostra o resultado', async ({ page, context }) => {
    await context.grantPermissions(['geolocation']);
    await context.setGeolocation({ latitude: RUA_VALENCIA.lat, longitude: RUA_VALENCIA.lon });
    await page.goto('/');
    await page.getByRole('button', { name: /Usar minha localização/ }).click();
    const resultado = page.locator('#resultado');
    await expect(resultado).toBeVisible({ timeout: 30000 });
    await expect(resultado).toContainText('Minha localização');
    await expect(resultado).toContainText('Ponto avaliado mais próximo');
  });

  test('endereço inexistente mostra mensagem de não encontrado', async ({ page }) => {
    await page.goto('/');
    await page.getByRole('button', { name: 'Rua', exact: true }).click();
    await page.locator('#input-consulta').fill('Rua Inexistente Xyzqq, Americana');
    await page.locator('#form-consulta button[type="submit"]').click();
    const resultado = page.locator('#resultado');
    await expect(resultado).toBeVisible({ timeout: 60000 });
    await expect(resultado).toContainText('Não encontrei esse endereço');
  });

  test('texto de privacidade está visível', async ({ page }) => {
    await page.goto('/');
    await expect(page.locator('#nota-privacidade')).toContainText('não é guardada');
  });
});
