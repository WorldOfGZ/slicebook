/** The body of a request that the API describes as text, and that is sent as it is. */
export const plain = (content: Blob | Uint8Array) => ({
  body: content as unknown as string,
  bodySerializer: (body: string) => body as unknown as Blob,
  headers: { 'Content-Type': 'application/octet-stream' },
});
