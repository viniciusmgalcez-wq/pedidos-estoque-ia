# Mobile app (Expo)

The Expo app uses the existing FastAPI backend and adapts its navigation and
content to phones, tablets, and desktop browsers. Wide screens use a sidebar;
phones use bottom navigation.

## Run on web

```bash
cd mobile
cp .env.example .env
npm install
npm run web
```

Open the URL printed by Expo (usually `http://localhost:8081`).

For a production web export:

```bash
npm run web:build
```

The static site is generated in `mobile/dist`.

## Run on a phone

Set `EXPO_PUBLIC_API_URL` to the backend's LAN URL, for example
`http://192.168.1.20:8000`, then run:

```bash
npm start
```

Scan the QR code with Expo Go. The phone and backend must be reachable on the
same network. The development API must bind to `0.0.0.0`.

## Configuration

`EXPO_PUBLIC_API_URL` is the backend origin without a trailing slash. Local web
development origins on ports 8081 and 19006 are included in the API's default
CORS allowlist. Add the deployed web origin explicitly to `CORS_ORIGINS` for
production; do not use a wildcard.

On native platforms, JWTs are stored with Expo SecureStore. Web builds use
browser local storage because SecureStore is not supported there.
