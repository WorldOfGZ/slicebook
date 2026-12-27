import { readFileSync } from 'node:fs';
import { join } from 'node:path';

import type { Locator, Page } from '@playwright/test';

import { ROOT } from '../screenshots/instance';

/** What the films say, and the examples in the language of the film. */
interface Words {
  locale: string;
  /** The film of a whole project: next to the object, then under the application. */
  project: Record<'file' | 'rest' | 'all' | 'versions' | 'needs' | 'done' | 'printing' | 'layers' | 'there' | 'label' | 'later', string>;
  /** The film of the part that breaks. Next to the object, when it holds, then when it broke, then when it is printed again. */
  before: string;
  broken: string;
  again: string;
  find: string;
  search: string;
  version: string;
  change: string;
  spool: string;
  settings: string;
  print: string;
  end: { words: string; more: string };
  /** The projects in the order of the list, with their tags. */
  projects: Record<string, { title: string; tags: string[]; description?: string }>;
  /** What was written on the versions of the arm, on its sliced file, and on its prints: the good one, and the one before. */
  comments: [string, string, string];
  sliced: string;
  note: string;
  lifted: string;
  /** The notes of the camera mount. */
  notes: { title: string; content: string }[];
  /** What is bought for the camera mount, by reference. */
  articles: Record<string, string>;
  spools: Record<string, string>;
  used: string;
  printer: string;
}

const PLACE = 'slicebook.eu';

export const WORDS: Record<'en' | 'fr', Words> = {
  en: {
    locale: 'en-US',
    project: {
      file: 'It starts with a file.',
      rest: 'Then comes all the rest.',
      all: 'All your projects, in one place.',
      versions: 'Every version, and what changed.',
      needs: 'What it takes, and what it costs.',
      done: 'What is done, and what is left.',
      printing: 'And how far the print is.',
      layers: 'Layer by layer.',
      there: 'And there it is.',
      label: 'A label on the box.',
      later: 'Ready to make again, months later.',
    },
    before: 'Printed last year.',
    broken: 'Broken today.',
    again: 'As good as new.',
    find: 'Find it.',
    search: 'camera',
    version: 'The right version.',
    change: 'And what changed in it.',
    spool: 'The spool, and what is left on it.',
    settings: 'The settings that worked.',
    print: 'Print it again.',
    end: {
      words: 'Your 3D printing projects, organized, on track and ready to make again.',
      more: `Free and open source, on your own server.<br><b>${PLACE}</b>`,
    },
    projects: {
      'Camera mount': {
        title: 'Camera mount', tags: ['camera', 'outdoor'],
        description: 'Holds a camera or a small telescope on a rail. 1/4 inch screw with a 12 mm washer. Print it flat, without supports.',
      },
      'Home server case': { title: 'Home server case', tags: ['electronics'] },
      'Spiral vase': { title: 'Spiral vase', tags: ['gift'] },
      'Feeder gear': { title: 'Feeder gear', tags: ['repair'] },
      'Drawer tray': { title: 'Drawer tray', tags: ['kitchen'] },
      'Oven knob': { title: 'Oven knob', tags: ['repair', 'kitchen'] },
      'Wall hook': { title: 'Wall hook', tags: ['workshop'] },
      'Cable clip, 18 mm': { title: 'Cable clip, 18 mm', tags: ['workshop'] },
    },
    comments: ['First draft.', 'Taller wall, one rib in the middle, countersunk holes.', 'Two side ribs: the one in the middle hid the slot.'],
    sliced: 'Brim of 5 mm.',
    note: 'Solid, and the screw slides well.',
    lifted: 'Two corners lifted. Brim next time.',
    notes: [
      {
        title: 'Assembly',
        content: '1. Screw the arm on the rail, **two M5 screws**.\n2. Slide the 1/4 inch screw in the slot, washer outside.\n3. Three M3 screws hold the ball joint. Do not force: PETG gives.\n',
      },
      { title: 'Print settings', content: '- PETG, 0.2 mm layers, 4 walls, 25 % gyroid\n- Flat on its base, **no supports**\n- 5 mm brim, or the corners lift\n' },
    ],
    articles: { 'IF-M3-57': 'M3 x 5.7 threaded insert', 'DIN 912': 'M3 x 12 screw' },
    spools: {},
    used: 'Halden PETG Signal Yellow',
    printer: 'Workshop printer',
  },
  fr: {
    locale: 'fr-FR',
    project: {
      file: 'Ça commence par un fichier.',
      rest: 'Puis vient tout le reste.',
      all: 'Tous vos projets, au même endroit.',
      versions: 'Chaque version, et ce qui a changé.',
      needs: 'Ce qu\'il faut, et ce que ça coûte.',
      done: 'Ce qui est fait, et ce qui reste.',
      printing: 'Et où en est l\'impression.',
      layers: 'Couche par couche.',
      there: 'Et l\'objet est là.',
      label: 'Une étiquette sur la boîte.',
      later: 'Prêt à refaire, des mois plus tard.',
    },
    before: 'Imprimée l\'an dernier.',
    broken: 'Cassée aujourd\'hui.',
    again: 'Comme neuve.',
    find: 'Retrouvez-la.',
    search: 'caméra',
    version: 'La bonne version.',
    change: 'Et ce qui a changé.',
    spool: 'La bobine, et ce qu\'il en reste.',
    settings: 'Les réglages qui ont marché.',
    print: 'Réimprimez-la.',
    end: {
      words: 'Vos projets d\'impression 3D, rangés, suivis et prêts à refaire.',
      more: `Libre et open source, sur votre propre serveur.<br><b>${PLACE}</b>`,
    },
    projects: {
      'Camera mount': {
        title: 'Support de caméra', tags: ['caméra', 'extérieur'],
        description: 'Tient une caméra ou une petite lunette sur un rail. Vis 1/4 de pouce avec une rondelle de 12 mm. À imprimer à plat, sans supports.',
      },
      'Home server case': { title: 'Boîtier de serveur', tags: ['électronique'] },
      'Spiral vase': { title: 'Vase spirale', tags: ['cadeau'] },
      'Feeder gear': { title: 'Engrenage du distributeur', tags: ['réparation'] },
      'Drawer tray': { title: 'Bac de tiroir', tags: ['cuisine'] },
      'Oven knob': { title: 'Bouton de four', tags: ['réparation', 'cuisine'] },
      'Wall hook': { title: 'Crochet mural', tags: ['atelier'] },
      'Cable clip, 18 mm': { title: 'Clip de câble, 18 mm', tags: ['atelier'] },
    },
    comments: ['Premier jet.', 'Paroi plus haute, une nervure au milieu, trous fraisés.', 'Deux nervures sur les côtés : celle du milieu cachait la fente.'],
    sliced: 'Bordure de 5 mm.',
    note: 'Solide, et la vis coulisse bien.',
    lifted: 'Deux coins se sont décollés. Bordure la prochaine fois.',
    notes: [
      {
        title: 'Montage',
        content: '1. Visser le bras sur le rail, **deux vis M5**.\n2. Glisser la vis de 1/4 de pouce dans la fente, rondelle à l\'extérieur.\n3. Trois vis M3 tiennent la rotule. Ne pas forcer : le PETG cède.\n',
      },
      { title: 'Réglages d\'impression', content: '- PETG, couches de 0,2 mm, 4 parois, gyroïde à 25 %\n- À plat sur sa base, **sans supports**\n- Bordure de 5 mm, sinon les coins se décollent\n' },
    ],
    articles: { 'IF-M3-57': 'Insert M3 x 5,7', 'DIN 912': 'Vis M3 x 12' },
    spools: {
      'Signal Yellow': 'Jaune signal', 'Deep Blue': 'Bleu profond', 'Shelf 1': 'Étagère 1', 'Shelf 2': 'Étagère 2', 'Dry box': 'Boîte sèche',
    },
    used: 'Halden PETG Jaune signal',
    printer: 'Imprimante de l\'atelier',
  },
};

/** What the application itself says, by its key. */
export function saysIn(language: 'en' | 'fr'): (path: string) => string {
  const all = JSON.parse(readFileSync(join(ROOT, 'frontend', 'src', 'locales', `${language}.json`), 'utf8')) as object;
  return (path) => path.split('.').reduce<unknown>((some, key) => (some as Record<string, unknown>)[key], all) as string;
}

export const button = (where: Page | Locator, name: string) => where.getByRole('button', { name, exact: true });
