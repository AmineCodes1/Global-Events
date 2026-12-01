# Recorded samples

The checked-in OpenSky, FIRMS, and Open-Meteo samples are small synthetic
fixtures for deterministic, credential-free replay tests. They are not live
provider observations. The mock API rewrites their timestamps as needed.

To replace or supplement them with provider samples, run
`python scripts/record_samples.py` after configuring API credentials in
environment variables. OpenSky and FIRMS need credentials; USGS and Open-Meteo
do not. Do not commit oversized or credential-bearing API responses.
