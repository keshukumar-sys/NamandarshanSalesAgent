# Final project changes

## Changes made
1. MongoDB connection in `app.py` is now created lazily and reused. It reads `MONGO_URI` and the database name from `config.py`.
2. `MONGO_DB` is now the single database-name setting across the app's MongoDB modules. If it is absent, the legacy default `temples_clone` is used.
3. Destination extraction now merges into the existing session booking data instead of replacing it. A destination, travel date, departure city, and traveller count remain available during later turns.
4. State/city destination requests now query the connected temple catalogue and list only records actually found there. The app does not invent destinations when a location has no matching records.
5. Pandit lookup now reads approved/published public profiles from the dedicated `pandits`, `pandit`, and `astrologers` collections. It falls back to `users` only when those collections are empty.
6. Ritual Pandit matching now recognizes Gruh/Griha/Grah/Graha Shanti spellings and filters profiles by their published expertise. If no exact match is listed, it says so and shows the available published Pandit profiles for manual confirmation.
7. Public Pandit output uses an allowlist. Private phone, email, address, KYC, banking, login, and identity fields are not returned.
8. English/Hinglish language detection remains per-message; Devanagari Hindi input is answered in Roman-script Hinglish. Other unsupported scripts default to English.
9. Added `.env.example`; the real `.env` is intentionally excluded from this archive.

## Setup
- Keep your existing `.env` in the project root, or create it from `.env.example`.
- Set `MONGO_DB` to the exact database name that contains your live collections.
- Install dependencies with `pip install -r requirements.txt`.
- Run `python -m streamlit run app.py`.

## Security action required
The ZIP uploaded for review contained live credentials in `.env`. Those credentials should be treated as exposed: rotate the MongoDB database user's password and revoke/regenerate the Groq API key (and any other live keys that were in that file). Do not upload or share the replacement `.env`.
