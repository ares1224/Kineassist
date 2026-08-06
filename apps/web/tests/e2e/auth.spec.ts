import { expect, test } from "@playwright/test";

/**
 * Tests end-to-end du parcours d'authentification et du garde-fou
 * anti-identification (sections 2, 4, 25). Nécessitent la stack complète
 * (`docker compose up`) démarrée sur les ports par défaut — voir README.
 */

test.describe("Authentification", () => {
  test("un compte non approuvé ne peut pas se connecter", async ({ page }) => {
    await page.goto("/register");
    const email = `e2e-${Date.now()}@example.com`;
    await page.getByLabel("Nom affiché").fill("Kiné E2E");
    await page.getByLabel("E-mail professionnel").fill(email);
    await page.getByLabel(/Mot de passe/).fill("motdepasse123");
    await page.getByRole("button", { name: "Créer mon compte" }).click();
    await expect(page.getByText(/en attente de validation/)).toBeVisible();

    await page.goto("/login");
    await page.getByLabel("E-mail professionnel").fill(email);
    await page.getByLabel("Mot de passe").fill("motdepasse123");
    await page.getByRole("button", { name: "Se connecter" }).click();
    await expect(page.getByText(/attente de validation/)).toBeVisible();
  });

  test("la page de connexion s'affiche et rappelle la finalité du produit", async ({ page }) => {
    await page.goto("/login");
    await expect(page.getByRole("heading", { name: "KinéAssist" })).toBeVisible();
    await expect(page.getByText(/réservée aux masseurs-kinésithérapeutes/)).toBeVisible();
  });
});
