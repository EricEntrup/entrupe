# Portfolio pilot

Set PORTFOLIO_DB to an absolute SQLite file in a private persistent directory
outside the repository. Set SESSION_SECRET to a stable random value. Without
PORTFOLIO_DB the existing website remains available with signup off.
Use one worker. Never commit the database or its journal.

Run pip install . and uvicorn entrupe.api:app. Open /studio, create an account
and preview the page before publishing. Share /p/username. Signing in replaces
the previous owner session. There is no password recovery in this pilot.

Use OPENROUTER_API_KEY for generation. Each published profile allows 30 questions
per clock hour with 100 total per hour across new profiles. Eric's demo is separate.
Before open registration add account throttling, recovery and backups.
