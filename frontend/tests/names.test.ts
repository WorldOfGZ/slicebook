import { describe, expect, it } from 'vitest';

import type { ProjectFile } from '@/api/client';
import { destinations } from '@/views/project/names';

const file = (name: string) => ({ id: name, name }) as ProjectFile;
const likely = (name: string, ...names: string[]) => destinations(name, names.map(file)).likely?.name;

describe('where a file goes', () => {
  it.each([
    ['arm_v2.stl', 'arm.stl'],
    ['ARM V12 (1).STL', 'arm.stl'],
    ['arm-final.stl', 'arm.stl'],
    ['arm_v3_final.stl', 'arm_v1.stl'],
    ['Étagère version 2.3mf', 'étagère.3mf'],
    ['plate_v2.gcode.3mf', 'plate.gcode.3mf'],
  ])('%s is probably a version of %s', (name, known) => {
    expect(likely(name, 'foot.stl', known)).toBe(known);
  });

  it.each([
    // Another part, however close its name is.
    ['Four_in_Orbit_1b_grille_arriere.3mf', 'Four_in_Orbit_1a_grille_avant.3mf'],
    ['jeton_2.stl', 'jeton_1.stl'],
    ['v2.stl', 'arm.stl'],
    // Another format.
    ['arm_v2.3mf', 'arm.stl'],
    ['plate.gcode.3mf', 'plate.3mf'],
  ])('%s is not taken for a version of %s', (name, known) => {
    expect(likely(name, known)).toBeUndefined();
  });

  it('is left to people when two files fit', () => {
    expect(likely('arm_v3.stl', 'arm_v1.stl', 'arm_v2.stl')).toBeUndefined();
  });

  it('offers the files of the same format, the closest name first', () => {
    const { files, same } = destinations('camera_arm.stl', ['foot.stl', 'arm.stl', 'camera arms.stl', 'a.3mf'].map(file));
    expect(files.map(({ name }) => name)).toEqual(['camera arms.stl', 'arm.stl', 'foot.stl']);
    expect(same).toBeUndefined();
    expect(destinations('FOOT.stl', files).same?.name).toBe('foot.stl');
  });
});
