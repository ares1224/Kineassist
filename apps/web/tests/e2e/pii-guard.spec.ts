import { expect, test } from "@playwright/test";

/**
 * Vérifie qu'un message contenant une donnée identifiante est bloqué côté
 * client avant envoi (section 4, 25). Nécessite un compte kiné déjà
 * approuvé — voir `apps/api/scripts/seed_demo.py` pour créer le compte de
 * démonstration `kine.demo@example.com` / `demodemodemo1`.
 */

test.describe("Garde-fou anti-identification", () => {
  test.skip(
    !process.env.E2E_DEMO_ACCOUNT_READY,
    "Nécessite le compte de démonstration seedé (voir scripts/seed_demo.py) et E2E_DEMO_ACCOUNT_READY=1"
  );

  test("un message contenant un nom est signalé et ne peut pas être envoyé", async ({ page }) => {
    await page.goto("/login");
    await page.getByLabel("E-mail professionnel").fill("kine.demo@example.com");
    await page.getByLabel("Mot de passe").fill("demodemodemo1");
    await page.getByRole("button", { name: "Se connecter" }).click();
    await expect(page).toHaveURL("/");

    const input = page.getByLabel("Message");
    await input.fill("M. Dupont a mal à l'épaule depuis trois semaines.");
    await expect(page.getByText(/donnée identifiante/)).toBeVisible();
    await expect(page.getByRole("button", { name: "Envoyer" })).toBeDisabled();
  });
});
