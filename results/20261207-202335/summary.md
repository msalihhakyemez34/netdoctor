# NetDoctor results (gemini-3.5-flash-lite, sets=basic, runs=1)

Failed runs (API errors) are left out of accuracy and averages.
Evidence: misattributed = real value credited to the wrong tool; fabricated = value that appears in no tool output.

| Variant | Accuracy | Avg. tool calls | Misattributed evidence | Fabricated evidence | Failed runs |
|---|---|---|---|---|---|
| refined_v2 | 92% (11/12) | 4.4 | 0% (0/35) | 0% (0/35) | 0 |

## Per scenario (correct runs / total runs)

| Scenario | refined_v2 |
|---|---|
| S01_healthy | 1/1 |
| S02_wifi_disconnected | 1/1 |
| S03_adapter_disabled | 1/1 |
| S04_dhcp_failure | 1/1 |
| S05_wrong_static_ip | 0/1 (WRONG_GATEWAY) |
| S06_wrong_gateway | 1/1 |
| S07_router_unresponsive | 1/1 |
| S08_bad_dns_server | 1/1 |
| S09_router_dns_broken | 1/1 |
| S10_isp_outage | 1/1 |
| S11_weak_signal | 1/1 |
| S12_site_down | 1/1 |