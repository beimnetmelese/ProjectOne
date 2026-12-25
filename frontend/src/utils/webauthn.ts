/**
 * Browser WebAuthn (FIDO2) helpers for real biometric / passkey enrollment and sign-in.
 */

function b64urlToBuffer(b64url: string): ArrayBuffer {
  const pad = '='.repeat((4 - (b64url.length % 4)) % 4);
  const b64 = (b64url + pad).replace(/-/g, '+').replace(/_/g, '/');
  const raw = atob(b64);
  const bytes = new Uint8Array(raw.length);
  for (let i = 0; i < raw.length; i++) {
    bytes[i] = raw.charCodeAt(i);
  }
  return bytes.buffer;
}

function bufferToB64url(buf: ArrayBuffer): string {
  const bytes = new Uint8Array(buf);
  let bin = '';
  for (let i = 0; i < bytes.byteLength; i++) {
    bin += String.fromCharCode(bytes[i]);
  }
  return btoa(bin).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

export function isWebAuthnSupported(): boolean {
  return typeof window !== 'undefined' && Boolean(window.PublicKeyCredential && navigator.credentials);
}

export async function createPasskeyCredential(publicKeyOptions: {
  challenge: string;
  rp: { name: string; id: string };
  user: { id: string; name: string; displayName: string };
  pubKeyCredParams: PublicKeyCredentialParameters[];
  timeout?: number;
  attestation?: AttestationConveyancePreference;
  authenticatorSelection?: AuthenticatorSelectionCriteria;
}) {
  if (!isWebAuthnSupported()) {
    throw new Error('Biometric / WebAuthn passkeys are not supported in this browser.');
  }

  const cred = (await navigator.credentials.create({
    publicKey: {
      ...publicKeyOptions,
      challenge: b64urlToBuffer(publicKeyOptions.challenge),
      user: {
        ...publicKeyOptions.user,
        id: b64urlToBuffer(publicKeyOptions.user.id),
      },
    },
  })) as PublicKeyCredential | null;

  if (!cred) {
    throw new Error('Passkey creation was cancelled.');
  }

  const response = cred.response as AuthenticatorAttestationResponse;
  const spki = response.getPublicKey ? response.getPublicKey() : null;
  if (!spki) {
    throw new Error('Browser did not return a public key (ES256 SPKI required).');
  }

  return {
    credential_id: cred.id,
    client_data_json: bufferToB64url(response.clientDataJSON),
    public_key: bufferToB64url(spki),
  };
}

export async function getPasskeyAssertion(publicKeyOptions: {
  challenge: string;
  rpId: string;
  timeout?: number;
  userVerification?: UserVerificationRequirement;
  allowCredentials?: { type: 'public-key'; id: string }[];
}) {
  if (!isWebAuthnSupported()) {
    throw new Error('Biometric / WebAuthn passkeys are not supported in this browser.');
  }

  const cred = (await navigator.credentials.get({
    publicKey: {
      ...publicKeyOptions,
      challenge: b64urlToBuffer(publicKeyOptions.challenge),
      allowCredentials: publicKeyOptions.allowCredentials?.map((c) => ({
        type: c.type,
        id: b64urlToBuffer(c.id),
      })),
    },
  })) as PublicKeyCredential | null;

  if (!cred) {
    throw new Error('Biometric verification was cancelled.');
  }

  const response = cred.response as AuthenticatorAssertionResponse;
  return {
    credential_id: cred.id,
    client_data_json: bufferToB64url(response.clientDataJSON),
    authenticator_data: bufferToB64url(response.authenticatorData),
    signature: bufferToB64url(response.signature),
  };
}
