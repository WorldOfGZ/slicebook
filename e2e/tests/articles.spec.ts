import type { Page } from '@playwright/test';

import { createProject, expect, fits, OWNER_STATE, test } from './fixtures';

/** Beside the drawers on a computer, in a window elsewhere: the card says the same thing. */
const cardOf = (page: Page, name: string) =>
  (page.viewportSize()?.width ?? 0) >= 1280
    ? page.getByRole('complementary', { name: 'Chosen item' })
    : page.getByRole('dialog', { name });
const drawer = (page: Page, name: string) => page.getByRole('main').getByRole('button', { name });

test.describe('the owner', () => {
  test.use({ storageState: OWNER_STATE });

  test('supplies are described once, and projects take them', async ({ page, checkAccessibility }) => {
    test.slow();
    const mark = Date.now().toString(36);
    const [screws, screw, nut] = [`Screws ${mark}`, `M3 x 12 ${mark}`, `M3 nut ${mark}`];

    // A category that nobody wrote yet comes with a drawing, that its words choose.
    await page.goto('/projects/articles');
    await page.getByRole('button', { name: 'New item' }).click();
    const form = page.getByRole('dialog', { name: 'New item' });
    await form.getByLabel('Name').fill(screw);
    await form.getByLabel('Category', { exact: true }).fill(screws);
    await expect(form.getByText('Drawing: Screw')).toBeVisible();
    await form.getByRole('button', { name: 'Change the drawing' }).click();
    await form.getByText('Spring', { exact: true }).click();
    await expect(form.getByText('Drawing: Spring')).toBeVisible();
    await expect(form.getByRole('radio')).toHaveCount(12);
    for (const colorScheme of ['light', 'dark'] as const) {
      await page.emulateMedia({ colorScheme });
      await checkAccessibility();
    }
    await fits(page);
    await form.getByLabel('Reference').fill('DIN 912');
    await form.getByLabel('Link').fill('https://www.example.com/m3x12');
    await form.getByRole('button', { name: 'Save' }).click();
    await expect(form).toBeHidden();
    await expect(page.getByRole('heading', { name: screws })).toBeVisible();

    // The next one finds the category in the list. A style that the security policy refuses would fail here.
    await page.getByRole('button', { name: 'New item' }).click();
    await form.getByLabel('Name').fill(nut);
    await form.getByRole('button', { name: 'Show the categories' }).click();
    await expect(page.getByRole('option', { name: screws })).toBeVisible();
    // The list hides the window from a screen reader while it is open, and belongs to no landmark.
    await checkAccessibility('region', 'aria-hidden-focus');
    await form.getByLabel('Category', { exact: true }).fill(screws.toUpperCase());
    await page.getByRole('option', { name: screws }).click();
    await expect(form.getByLabel('Category', { exact: true })).toHaveValue(screws);
    // It is there already: nothing asks for its drawing.
    await expect(form.getByRole('button', { name: 'Change the drawing' })).toHaveCount(0);
    await form.getByRole('button', { name: 'Save' }).click();
    await expect(form).toBeHidden();

    // Found by the reference as by the name.
    const find = page.getByLabel('Find an item');
    await find.fill(`m3x12 912 ${mark}`);
    await expect(drawer(page, screw)).toBeVisible();
    await expect(drawer(page, nut)).toHaveCount(0);
    await find.fill(`nothing ${mark}`);
    await expect(page.getByText('No item matches.')).toBeVisible();
    await find.fill(mark);
    await expect(drawer(page, nut)).toBeVisible();
    for (const colorScheme of ['light', 'dark'] as const) {
      await page.emulateMedia({ colorScheme });
      await checkAccessibility();
    }
    await fits(page);

    // Its drawing and its name are changed for all of its articles.
    await page.getByRole('button', { name: `Change: ${screws}` }).click();
    const category = page.getByRole('dialog', { name: 'Change the category' });
    await expect(category.getByRole('radio', { name: 'Spring' })).toBeChecked();
    await category.getByText('Screw', { exact: true }).click();
    await category.getByLabel('Name').fill(`Bolts ${mark}`);
    await checkAccessibility();
    await fits(page);
    await category.getByRole('button', { name: 'Save' }).click();
    await expect(category).toBeHidden();
    await expect(page.getByRole('heading', { name: `Bolts ${mark}` })).toBeVisible();

    // A project takes it, and its card says so.
    const title = `Shelf ${mark}`;
    await createProject(page, title);
    await page.getByRole('region', { name: 'Parts list' }).getByRole('button', { name: 'Add supplies' }).click();
    const supplies = page.getByRole('dialog', { name: 'Add supplies' });
    await supplies.getByLabel('Find an item').fill(mark);
    await supplies.getByRole('button', { name: `One more: ${screw}` }).click();
    await supplies.getByRole('button', { name: 'Add to the project' }).click();
    await expect(supplies).toBeHidden();
    // From one view of the projects to the other.
    await page.goto('/projects');
    await page.getByRole('radio', { name: 'Supplies' }).check();
    await expect(page).toHaveURL('/projects/articles');
    await find.fill(mark);
    await drawer(page, screw).click();
    const card = cardOf(page, screw);
    await expect(card).toContainText('Used in 1 project');
    await expect(card.getByRole('link', { name: 'example.com' })).toHaveAttribute('rel', 'noopener noreferrer');
    await checkAccessibility();

    // What a project takes stays, and what no project takes goes.
    await card.getByRole('button', { name: 'Change' }).click();
    const edited = page.getByRole('dialog', { name: 'Change the item' });
    await edited.getByRole('button', { name: 'Delete' }).click();
    await expect(edited.getByRole('alert')).toBeVisible();
    await page.keyboard.press('Escape');
    await expect(edited).toBeHidden();
    await cardOf(page, screw).getByRole('link', { name: title }).click();
    await expect(page.getByRole('heading', { name: title, level: 1 })).toBeVisible();

    await page.goto('/projects/articles');
    await find.fill(mark);
    await drawer(page, nut).click();
    await cardOf(page, nut).getByRole('button', { name: 'Change' }).click();
    await edited.getByRole('button', { name: 'Delete' }).click();
    await page.getByRole('dialog', { name: `Delete ${nut}?` }).getByRole('button', { name: 'Delete' }).click();
    await expect(drawer(page, nut)).toHaveCount(0);
    await expect(drawer(page, screw)).toBeVisible();
  });
});
