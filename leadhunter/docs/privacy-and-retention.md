# Privacy and Retention

LeadHunter stores pipeline records in local SQLite by default, or in PostgreSQL when `DATABASE_URL` is configured. Raw input files and exports remain in the local `data/` directory. Keep local data out of Git and restrict access to the machine.

The optional Google Places preview is separate from the lead pipeline. Its response is displayed for the current request only; it is not cached, persisted, analyzed, or exported. Keep Google Maps attribution visible and comply with the [Places API policies](https://developers.google.com/maps/documentation/places/web-service/policies). Usage-based charges may apply; monitor project quotas and pricing.

OpenStreetMap and Overture searches are cached in the running app for 24 hours and imported into the lead pipeline when selected. Overture records include upstream source metadata in the raw discovery snapshot; its attribution and license requirements can vary by source. Review [Overture attribution guidance](https://docs.overturemaps.org/attribution/) before reuse or redistribution. Foursquare OS Places files are user-uploaded and retained with other raw imports; review the applicable Apache 2.0 and portal terms before redistribution.

Before using real prospect data:

- Establish a lawful basis and consent or outreach policy.
- Define retention periods for raw files, database records, and exports.
- Use public business contact information only.
- Add opt-out handling to outreach events.
- Establish deletion and backup procedures.
- Minimize local copies and remove temporary imports after processing.
- Do not expose a hosted instance containing real prospect data until user authentication and authorization are implemented.
