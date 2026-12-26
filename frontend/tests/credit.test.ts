import { DOMWrapper, flushPromises, mount } from '@vue/test-utils';
import { createPinia } from 'pinia';
import { describe, expect, it } from 'vitest';

import type { Project } from '@/api/client';
import CreditLine from '@/components/CreditLine.vue';
import { deedOf } from '@/licenses';
import ProjectDialog from '@/views/project/ProjectDialog.vue';

import { fail, NOBODY, serve } from './server';

const page = new DOMWrapper(document.body);
const dialog = () => page.get('[role="dialog"]');
const label = (text: string) => {
  const found = dialog().findAll('label').find((one) => one.text() === text);
  if (!found) throw new Error(`no field "${text}"`);
  return dialog().get(`[id="${found.attributes('for')}"]`);
};

const PROJECT = {
  id: 'p1', title: 'Lamp', description: '', status: 'active', tags: [], ...NOBODY,
  files: [{ id: 'arm', name: 'arm.3mf', versions: [] }],
} as unknown as Project;

async function change(project: Partial<Project>, credits: unknown = []) {
  const requests = serve({
    'GET /projects': [],
    'GET /projects/p1/credits': credits,
    'PATCH /projects/p1': PROJECT,
  });
  const wrapper = mount(ProjectDialog, {
    props: { open: false, project: { ...PROJECT, ...project } },
    global: { plugins: [createPinia()] },
    attachTo: document.body,
  });
  await wrapper.setProps({ open: true });
  await flushPromises();
  const save = async () => {
    await dialog().get('form').trigger('submit');
    await flushPromises();
    const { designer, license, origin } = requests.at(-1)?.body as Project;
    return { designer, license, origin };
  };
  return { requests, save };
}

describe('who designed a model', () => {
  it.each([
    [NOBODY, ''],
    [{ ...NOBODY, designer: 'Marie' }, 'Designed by Marie'],
    [{ ...NOBODY, license: 'reserved' }, 'All rights reserved'],
    [{ ...NOBODY, origin: 'https://example.com' }, 'Original page'],
    [{ designer: 'Marie', license: 'Mine', origin: '' }, 'Designed by Marie, Mine'],
  ])('is told in one line', (of, text) => {
    const wrapper = mount(CreditLine, { props: { of } });
    expect(wrapper.find('p').exists() ? wrapper.text() : '').toBe(text);
  });

  it.each([
    ['CC0 1.0', 'https://creativecommons.org/publicdomain/zero/1.0/'],
    ['CC BY-SA 3.0', 'https://creativecommons.org/licenses/by-sa/3.0/'],
    ['GPL 3.0', 'https://www.gnu.org/licenses/gpl-3.0.html'],
    ['MIT', 'https://opensource.org/license/mit'],
    ['CC BY something', undefined],
    ['reserved', undefined],
  ])('leads to the text of %s', (license, address) => {
    expect(deedOf(license)).toBe(address);
  });

  const SAID = [
    { file: 'arm.3mf', designer: 'Marie', license: 'CC BY 4.0' },
    { file: 'base.3mf', designer: '', license: 'Do what you want' },
  ];

  it('is not written because a file says it', async () => {
    const { save } = await change({}, SAID);
    expect(dialog().get('details').attributes('open')).toBeDefined();
    expect(dialog().findAll('details li')).toHaveLength(2);
    expect(await save()).toEqual(NOBODY);
  });

  it('is taken from a file by a person', async () => {
    const { save } = await change({}, SAID);
    await dialog().get('[aria-label="Use it: arm.3mf says: Marie, CC BY 4.0"]').trigger('click');
    expect(dialog().findAll('details li')).toHaveLength(1);
    expect((label('Licence').element as HTMLSelectElement).value).toBe('CC BY 4.0');
    await dialog().get('details li button').trigger('click');
    expect((label('Name of the licence').element as HTMLInputElement).value).toBe('Do what you want');
    expect(await save()).toEqual({ designer: 'Marie', license: 'Do what you want', origin: '' });
  });

  it('is typed, with a licence of the list or another one', async () => {
    const { save, requests } = await change({ files: [], license: 'Mine' });
    expect(requests.map(({ route }) => route)).not.toContain('GET /projects/p1/credits');
    expect((label('Licence').element as HTMLSelectElement).value).toBe('other');
    await label('Name of the licence').setValue('MIT');
    expect(dialog().text(), 'the field stays while someone types').toContain('Name of the licence');
    await label('Licence').setValue('reserved');
    expect(dialog().text()).not.toContain('Name of the licence');
    await label('Page it comes from').setValue('https://example.com/12');
    expect(await save()).toEqual({ designer: '', license: 'reserved', origin: 'https://example.com/12' });
  });

  it('can be typed when the files do not answer', async () => {
    const { save } = await change({}, fail(503, 'library_unavailable'));
    expect(dialog().get('details').attributes('open')).toBeUndefined();
    await label('Who designed it').setValue('Marie');
    expect(await save()).toEqual({ ...NOBODY, designer: 'Marie' });
  });
});
