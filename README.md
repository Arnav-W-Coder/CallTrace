# CallTrace

**What happened in the 15 seconds before a video call froze?** A speed test after the meeting can miss the entire incident. CallTrace keeps a rolling connection history on your laptop. Mark a freeze, then inspect which paths slowed down together.

## Try it in a minute

Use Python 3.10+ with SQLite. No pip installs, accounts, API keys or cloud services.

```sh
git clone https://github.com/Arnav-W-Coder/CallTrace.git
cd CallTrace
python app.py --demo
```

Open **http://127.0.0.1:8765**. On Windows you can use `py` instead of `python`. Select each freeze report to zoom in. The gold band covers the 15 seconds leading up to the marker. The older event shows a local spike alongside both external spikes. The newer event leaves the gateway stable. All 300 demo readings are synthetic. Stop with Ctrl+C.

## Capture a real incident

Run `python app.py --gateway 192.168.1.1` with **your own router's IPv4 address**. Look for Default Gateway in Windows `ipconfig`, use `ip route show default` on Linux or `route -n get default` on macOS. Running `python app.py` alone skips the router measurement.

1. Leave the terminal running and allow at least 45 seconds for a baseline, ideally 135 seconds.
2. During a call, click **Mark a freeze** promptly when the picture stalls. The timestamp reflects your click. CallTrace never accesses the meeting itself.
3. Compare the paths, then try a change such as moving closer to the router. Export CSV before and after. Empty cells are unavailable measurements. p95 is the nearest-rank 95th percentile of successful timings in the selected range.

| Pattern | What to test next |
| --- | --- |
| Gateway and both external paths slow together | Repeat near the access point or over Ethernet. Device load could also affect all three. |
| Both external paths slow while gateway stays stable | Check for competing uploads, VPN effects or an upstream issue. |
| One external path slows | Compare endpoints before blaming the entire connection. |
| No shared slowdown | Inspect meeting-app statistics and CPU load. Short interruptions can fall between samples. |

## System design

- **Collector** runs up to three probes concurrently every three seconds. A monotonic clock times TCP connects to 1.1.1.1 and 8.8.8.8 on port 443. The optional OS ping measures gateway ICMP time. External endpoints see the source IP. Stop the process to stop probes.
- **Storage** uses SQLite WAL with integer Unix-second primary keys. A single writer prunes records older than seven days on each sample. Each API request reads samples and markers in one transaction. A 24-hour view holds about 28,800 samples at full cadence. The demo uses a separate database.
- **Analysis** compares each path with its own median over the prior 120 seconds, excluding the final 15 seconds. A baseline requires ten successes. With at least three recent rows, two missing or slow readings flag a path. Slow means above both 3× median and median plus 25 ms locally or 80 ms externally. These are tunable heuristics. Indexed time ranges and binary searches limit work per marker.
- **Dashboard** polls a loopback-only Python HTTP service every three seconds. Canvas renders gaps, markers and sample values. GET /report?m=15 returns JSON with the latest 50 markers in range. GET /data.csv?m=15 exports raw timings. Allowed ranges are 15, 60 and 1440 minutes. POST /mark checks the local origin and a custom header.

### Boundaries

A TCP connection measures a different path and protocol from meeting media. Missing values can mean a blocked probe, unsupported ping output, a timeout or a missing executable. They are **not a packet-loss estimate**. A router may deprioritize ICMP. Keep one collector running per database and use separate working directories for different networks to avoid mixing baselines. Files stay in the working directory until removed. Retention runs only while collecting. Use on networks where probing is permitted.

## Reproducible evaluation

Run `python -m unittest -v` offline. Tests cover baseline availability, isolated spikes, missing paths, future samples, percentiles, simulated incidents, OS ping parsing and a loopback TCP connection.

For a field study, run paired ten-minute sessions at the same desk on Wi-Fi and Ethernet, alternating order over several days. Use the same device and meeting workload. Record freezes independently, including sessions with none. Compare freezes per hour and p95 by condition. Count how often the detector also flags randomly selected windows without reported freezes. Report missing coverage and keep synthetic examples separate from field results.
