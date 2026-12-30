import { api, type InstanceSettings, unwrap } from './client';

/**
 * Change some settings of the server, and leave the others as they are now. Someone else may have
 * changed them since this page was opened, to stop every public link for example.
 */
export async function changeSettings(what: Partial<InstanceSettings>): Promise<InstanceSettings> {
  const { settings } = await unwrap(api.GET('/api/v1/settings'));
  return unwrap(api.PUT('/api/v1/settings', { body: { ...settings, ...what } }));
}
