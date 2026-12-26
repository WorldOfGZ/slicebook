/** What the film says, and the examples in the language of the film. */
interface Words {
  locale: string;
  /** Next to the object, when it holds, then when it broke, then when it is printed again. */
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
  /** What was written on the versions of the arm, and on its good print. */
  comments: [string, string, string];
  note: string;
  spools: Record<string, string>;
  used: string;
  printer: string;
}

const PLACE = 'slicebook.eu';

export const WORDS: Record<'en' | 'fr', Words> = {
  en: {
    locale: 'en-US',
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
      words: 'Your 3D printing projects, and every version of them.',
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
    note: 'Solid, and the screw slides well.',
    spools: {},
    used: 'Halden PETG Signal Yellow',
    printer: 'Workshop printer',
  },
  fr: {
    locale: 'fr-FR',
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
      words: 'Vos projets d\'impression 3D, et chacune de leurs versions.',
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
    note: 'Solide, et la vis coulisse bien.',
    spools: {
      'Signal Yellow': 'Jaune signal', 'Deep Blue': 'Bleu profond', 'Shelf 1': 'Étagère 1', 'Shelf 2': 'Étagère 2', 'Dry box': 'Boîte sèche',
    },
    used: 'Halden PETG Jaune signal',
    printer: 'Imprimante de l\'atelier',
  },
};
