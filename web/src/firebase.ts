// Sign-in (D47): the user flow signs in anonymously and invisibly, so a visitor sees
// no login but still has an id (private runs, per-person limits). Region builds need
// a Google account. The API checks every token with Google before trusting it.

import { initializeApp } from "firebase/app";
import {
  GoogleAuthProvider,
  getAuth,
  linkWithPopup,
  onAuthStateChanged,
  signInAnonymously,
  signInWithCredential,
  signInWithPopup,
  signOut,
  type AuthError,
  type User,
} from "firebase/auth";

const config = {
  apiKey: import.meta.env.VITE_FIREBASE_API_KEY,
  authDomain: import.meta.env.VITE_FIREBASE_AUTH_DOMAIN,
  projectId: import.meta.env.VITE_FIREBASE_PROJECT_ID,
  appId: import.meta.env.VITE_FIREBASE_APP_ID,
};

export const configured = Boolean(config.apiKey);
const app = configured ? initializeApp(config) : null;
export const auth = app ? getAuth(app) : null;

// Resolves once Firebase has restored (or not) the session from the last visit.
const ready: Promise<void> = new Promise((resolve) => {
  if (!auth) return resolve();
  const stop = onAuthStateChanged(auth, () => {
    stop();
    resolve();
  });
});

export function watchUser(callback: (user: User | null) => void): () => void {
  return auth ? onAuthStateChanged(auth, callback) : () => undefined;
}

/** A visitor id for the user flow: the existing session, or a silent anonymous sign-in. */
export async function ensureVisitor(): Promise<User | null> {
  await ready;
  if (!auth) return null;
  if (auth.currentUser) return auth.currentUser;
  try {
    return (await signInAnonymously(auth)).user;
  } catch {
    return null; // on a developer's machine the API accepts requests without a token
  }
}

/**
 * Google sign-in for the admin view. An anonymous visitor keeps their runs: the account is upgraded in place.
 * Exactly one popup, opened straight from the click: a browser blocks any popup opened after waiting on something.
 */
export async function signInWithGoogle(): Promise<User> {
  if (!auth) throw new Error("Sign-in is not configured for this build");
  const provider = new GoogleAuthProvider();
  provider.setCustomParameters({ prompt: "select_account" });
  const current = auth.currentUser;
  if (!current?.isAnonymous) return (await signInWithPopup(auth, provider)).user;
  try {
    return (await linkWithPopup(current, provider)).user;
  } catch (reason) {
    // That Google account already has a user here (anyone who signed in before): sign in to it with the credential
    // this popup already returned, rather than opening a second popup the browser would block.
    const credential = GoogleAuthProvider.credentialFromError(reason as AuthError);
    if ((reason as AuthError).code === "auth/credential-already-in-use" && credential) {
      return (await signInWithCredential(auth, credential)).user;
    }
    throw reason;
  }
}

/** A failed Google sign-in, in plain words and with what to do next. */
export function signInProblem(reason: unknown): string {
  const code = (reason as { code?: string } | null)?.code ?? "";
  if (code === "auth/popup-blocked") {
    return "Your browser blocked the Google sign-in window. Allow pop-ups for this site (the icon at the right of the address bar), then press the button again.";
  }
  if (code === "auth/popup-closed-by-user" || code === "auth/cancelled-popup-request") {
    return "The Google window closed before sign-in finished. Press the button to try again.";
  }
  if (code === "auth/unauthorized-domain") {
    return `Google sign-in is not enabled for ${window.location.host}. Open the app at aibuilder2026.web.app, or add this domain under Firebase Authentication, Settings, Authorised domains.`;
  }
  if (code === "auth/network-request-failed") return "Google could not be reached. Check the connection and try again.";
  return reason instanceof Error ? reason.message : String(reason);
}

export async function signOutNow(): Promise<void> {
  if (auth) await signOut(auth);
}

export async function idToken(): Promise<string | null> {
  await ready;
  return auth?.currentUser ? auth.currentUser.getIdToken() : null;
}
