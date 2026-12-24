/** The server did not give a file. Nothing is wrong with this device, and trying again rarely helps. */
export class Refused extends Error {
  constructor(
    readonly url: string,
    readonly status: number,
    /** Why, as the API says it. Empty when the answer comes from something in front of the server. */
    readonly code = '',
  ) {
    super(`answer ${status} ${code}`.trim());
  }
}

/** Read the refusal of a file. */
export async function refusalOf(url: string, answer: Response): Promise<Refused> {
  const said = (await answer.json().catch(() => undefined)) as { code?: unknown } | null | undefined;
  return new Refused(url, answer.status, typeof said?.code === 'string' ? said.code : undefined);
}
