# NMS Voter List Pro (NMS Tech Bangla)

## Set up
1. **Login:** edit the top of `config.js` (change the default password before going live).
2. **D1:** `npx wrangler d1 create seat-001`, then import your data. A `.db` file must first be dumped to SQL:
   `sqlite3 seat-001.db .dump > seat-001.sql` (remove the `BEGIN TRANSACTION;` and `COMMIT;` lines), then
   `npx wrangler d1 execute seat-001 --remote --file=seat-001.sql`
3. Paste the Database ID into that seat in `d1-config.js`.
4. **Token:** Cloudflare dashboard → My Profile → API Tokens, with D1 permission. Set `CF_ACCOUNT_ID` and `CF_API_TOKEN` as environment variables (safer), or paste them in `d1-config.js`.

Table: `voters(id, seat_no, division, district, upazila, union_pourashava, ward, village_area, center_name, serial_no, voter_no, name, father_name, mother_name, occupation, dob, address, gender, status)`

## Run and deploy
- Local (Node 20+): `npm start`, open http://localhost:3000
- GitHub (keep the repo **private**): `git init && git add . && git commit -m "init" && git branch -M main && git remote add origin <repo-url> && git push -u origin main`
- Vercel: import the repo, add `CF_ACCOUNT_ID`, `CF_API_TOKEN`, `ADMIN_PASSWORD`, `SESSION_SECRET` (long random text), deploy.

This build targets Vercel; Cloudflare Pages would need a Pages Functions adapter.
