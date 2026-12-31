import createClient from 'openapi-fetch';

import { hear } from '@/fresh';

import type { components, paths } from './schema';

type Schemas = components['schemas'];
export type Account = Schemas['Account'];
export type Activity = Schemas['Activity'];
export type Article = Schemas['Article'];
export type ArticleCategory = Schemas['ArticleCategory'];
export type Articles = Schemas['Articles'];
export type ArticleShape = Schemas['ArticleShape'];
export type Backups = Schemas['Backups'];
export type Comparison = Schemas['Comparison'];
export type Cost = Schemas['Cost'];
export type CreditProposal = Schemas['CreditProposal'];
export type Details = Schemas['Details'];
export type FilamentLook = Schemas['FilamentLook'];
export type FilamentUse = Schemas['FilamentUse'];
export type FileRole = Schemas['FileRole'];
export type FittingFile = Schemas['FittingFile'];
export type Hardware = Schemas['Hardware'];
export type ImportFolder = Schemas['ImportFolder'];
export type InstanceSettings = Schemas['InstanceSettings'];
export type Integration = Schemas['IntegrationView'];
export type LibraryCheck = Schemas['LibraryCheck'];
export type Link = Schemas['Link'];
export type LinkInfo = Schemas['LinkInfo'];
export type Material = Schemas['MaterialView'];
export type LogEntry = Schemas['LogEntry'];
export type LogLevel = Schemas['Level'];
export type Losses = Schemas['Losses'];
export type Member = Schemas['Member'];
export type Note = Schemas['Note'];
export type Loaded = Schemas['Loaded'];
export type NewPrint = Schemas['NewPrint'];
export type ObjectPicture = Schemas['ObjectPicture'];
export type OldNote = Schemas['OldNote'];
export type Offer = Schemas['OfferView'];
export type Photo = Schemas['Photo'];
export type Piece = Schemas['Piece'];
export type Planned = Schemas['Planned'];
export type PlannedInProject = Schemas['PlannedInProject'];
export type PoorerFile = Schemas['PoorerFile'];
export type Print = Schemas['Print'];
export type Printer = Schemas['PrinterView'];
export type PrinterMemory = Schemas['PrinterMemory'];
export type PrinterSettings = Schemas['PrinterSettings'];
export type PrinterSetup = Schemas['PrinterSetup'];
export type PrintInProject = Schemas['PrintInProject'];
export type Project = Schemas['ProjectView'];
export type ProjectSize = Schemas['ProjectSize'];
export type Plate = Schemas['Plate'];
export type ProjectFile = Schemas['File'];
export type ProjectLink = Schemas['ProjectLink'];
export type ProjectRole = Schemas['ProjectRole'];
export type ProjectStatus = Schemas['ProjectStatus'];
export type ProjectSummary = Schemas['ProjectSummary'];
export type RecentFile = Schemas['RecentFile'];
export type Release = Schemas['ReleaseView'];
export type RememberedJob = Schemas['RememberedJob'];
export type Role = Schemas['Role'];
export type Scope = Schemas['Scope'];
export type ServerStorage = Schemas['StorageView'];
export type SettingField = Schemas['SettingField'];
export type SearchHit = Schemas['Hit'];
export type SessionState = Schemas['SessionState'];
export type SignedInBrowser = Schemas['SignedInBrowser'];
export type Sheet = Schemas['Sheet'];
export type SheetPrint = Schemas['SheetPrint'];
export type Slicing = Schemas['Slicing'];
export type Share = Schemas['Share'];
export type SettingChange = Schemas['SettingChange'];
export type Spool = Schemas['SpoolView'];
export type Token = Schemas['Token'];
export type TrashItem = Schemas['TrashItem'];
export type TwoStepSecret = Schemas['TwoStepSecret'];
export type UndrawnFile = Schemas['UndrawnFile'];
export type Updates = Schemas['UpdatesView'];
export type UploadState = Schemas['UploadState'];
export type Version = Schemas['Version'];
export type VersionState = Schemas['VersionState'];
export type WaitingFile = Schemas['WaitingFileView'];
export type WorkedSettings = Schemas['WorkedSettings'];
export type Place = Schemas['Place'];
export type Point = Schemas['Point'];

export const PROJECT_STATUSES: ProjectStatus[] = ['idea', 'active', 'done', 'archived'];
export const PROJECT_ROLES: ProjectRole[] = ['viewer', 'editor', 'owner'];
export const PRINT_RESULTS: Print['result'][] = ['success', 'partial', 'failed'];
export const PRINT_CAUSES: NonNullable<Print['cause']>[] = [
  'adhesion', 'supports', 'clog', 'shift', 'filament', 'power', 'model', 'other',
];
export const FILE_ROLES: FileRole[] = ['source', 'mesh', 'sliced', 'other'];

/**
 * Codes the server returns, plus "network" when it does not answer at all, and "front_sign_in" when
 * a sign-in in front of it does.
 */
export type ErrorCode = Schemas['ErrorCode'] | 'network' | 'front_sign_in';

/** A failed request. Show `errors.<code>` to the user. The message is for developers. */
export class ApiFailure extends Error {
  constructor(
    readonly code: ErrorCode,
    message: string,
  ) {
    super(message);
    this.name = 'ApiFailure';
  }
}

// The types come from docs/openapi.json: `npm run api:types`.
export const api = createClient<paths>({
  baseUrl: globalThis.location.origin,
  // Resolved at call time, so that tests can replace it. The server never sends anywhere else: an
  // answer that does comes from something in front of it, and following it would only fail.
  fetch: (request) => globalThis.fetch(request, { redirect: 'manual' }),
});

/** Set by the session store: the proof sent with every change, and what to do when signed out. */
export const connection: {
  csrfToken?: string;
  onSignedOut?: () => void;
  onFrontSignIn?: () => void;
  /** Nothing answered: perhaps nothing does (reach.ts). */
  onLost?: () => void;
  /** Something that nobody expected, for the logs of the server (problems.ts). */
  onProblem?: (problem: unknown, level?: 'error' | 'warning') => void;
  /** Asks for the password again, and tells whether it was given. */
  onConfirm?: () => Promise<boolean>;
} = {};

api.use({
  onRequest({ request }) {
    if (connection.csrfToken && request.method !== 'GET') {
      request.headers.set('X-CSRF-Token', connection.csrfToken);
    }
    return request;
  },
  onResponse: ({ response }) => hear(response),
});

type Reply<T> = { data?: T; error?: unknown; response: Response };

/** Return the data of a request, or throw an ApiFailure. */
export async function unwrap<T>(request: Promise<Reply<T>>): Promise<T> {
  let reply: Reply<T>;
  try {
    reply = await request;
  } catch (cause) {
    // Unless the page itself gave it up.
    if ((cause as Error).name !== 'AbortError') connection.onLost?.();
    throw new ApiFailure('network', String(cause));
  }
  if (reply.response.ok) return reply.data as T;
  const { code, message } = (reply.error ?? {}) as Partial<Schemas['ApiError']>;
  if (code === 'signed_out') connection.onSignedOut?.();
  // A proxy in front of the server may answer with a page of its own, or ask for a sign-in.
  const { status, type } = reply.response;
  const front = type === 'opaqueredirect' || (status === 401 && !code);
  if (front) connection.onFrontSignIn?.();
  // Only a problem with what is in front of the server gives an answer that is not ours.
  else if (!code) {
    connection.onLost?.();
    connection.onProblem?.(new Error(`answer ${status} that is not from Slicebook`), 'warning');
  }
  const unexplained = front ? 'front_sign_in' : status === 413 ? 'too_large' : 'network';
  throw new ApiFailure(code ?? unexplained, message ?? 'Unexpected answer');
}
