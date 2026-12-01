# NiFi flow definitions

These eight process-group definitions were exported from the live NiFi 2.6.0
instance: shared-services, four source ingesters, lake-writer, alerts, and demo
tools. The source definitions include their bronze, silver, gold, and metrics
branches. A controlled USGS demo verified the silver and gold Parquet writes,
quake-weather enrichment, metrics, and the alert outbox. The alert payload was
archived and remains pending because the Function URL is unset.

Exports reference root-scoped controller services and the `events-params`
context; map those dependencies when importing into another NiFi instance.
Sensitive properties use parameter references; no literal credential fields
were found in the exported groups. Preserve queued error FlowFiles when
importing or testing—do not purge them without authorization.

The Open-Meteo export does not yet include the separate hourly archive branch.
Build and verify it in the NiFi UI using `docs/nifi-flow-notes.md`, then replace
this export from NiFi so the checked-in definition matches the live canvas.
