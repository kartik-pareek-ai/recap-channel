# OAuth setup for the recap channel

## What you need

Create an OAuth 2.0 client in Google Cloud Console and get a refresh token.
The pipeline uses the refresh token to upload videos to your YouTube channel.

## Scopes required

- `https://www.googleapis.com/auth/youtube.upload`  (upload videos)
- `https://www.googleapis.com/auth/youtube.readonly` (read channel/video metadata)
- `https://www.googleapis.com/auth/youtube` (manage channel; optional but recommended)

## Steps

1. Go to Google Cloud Console -> create a project (or use an existing one).
2. Enable the **YouTube Data API v3** for the project.
3. OAuth consent screen: set user type (External), add your Google account as a test user.
   Add the scopes listed above.
4. Credentials -> Create Credentials -> OAuth client ID -> Application type: **Desktop app**.
   Download the JSON; note `client_id` and `client_secret`.
5. Generate a refresh token. Easiest: use the Google OAuth Playground
   (https://developers.google.com/oauthplayground):
   - Settings (gear) -> "Use your own OAuth credentials" -> paste client_id and client_secret.
   - Select scopes above -> Authorize APIs -> sign in with the Google account that owns the target YouTube channel -> allow.
   - Exchange authorization code for tokens -> copy the `refresh_token`.
6. Add GitHub secrets to `kartik-pareek-ai/recap-channel`:
   - `YOUTUBE_CLIENT_ID`
   - `YOUTUBE_CLIENT_SECRET`
   - `YOUTUBE_REFRESH_TOKEN`
7. (Optional) Cookies for downloading age/region-restricted source videos:
   - Export cookies from your browser (Netscape format) for youtube.com.
   - Either save as a file and set `COOKIES_FILE`, or paste content into secret `COOKIES_CONTENT`.
8. Optional repo variable: `PRIVACY_STATUS` = `public` / `unlisted` / `private` (default public).

## Notes

- Keep the OAuth app in "Testing" mode is fine for personal use; refresh tokens for testing apps
  expire after 7 days unless you publish the app or add the account as a test user.
- Never commit secrets. The pipeline reads them from environment / GitHub secrets only.
- The target channel must be the channel owned by the Google account used to mint the refresh token.
