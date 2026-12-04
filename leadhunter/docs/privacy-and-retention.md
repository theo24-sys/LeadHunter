# Privacy and Retention

LeadHunter stores pipeline records in local SQLite by default, or in PostgreSQL when `DATABASE_URL` is configured. Raw input files and exports remain in the local `data/` directory. Keep local data out of Git and restrict access to the machine.

Before using real prospect data:

- Establish a lawful basis and consent or outreach policy.
- Define retention periods for raw files, database records, and exports.
- Use public business contact information only.
- Add opt-out handling to outreach events.
- Establish deletion and backup procedures.
- Minimize local copies and remove temporary imports after processing.
- Do not expose a hosted instance containing real prospect data until user authentication and authorization are implemented.
