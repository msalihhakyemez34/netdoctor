# NetDoctor results (gemini-3.5-flash-lite, sets=hard, runs=1)

Failed runs (API errors) are left out of accuracy and averages.
Evidence: misattributed = real value credited to the wrong tool; fabricated = value that appears in no tool output.

| Variant | Accuracy | Avg. tool calls | Misattributed evidence | Fabricated evidence | Failed runs |
|---|---|---|---|---|---|
| zero_shot | 100% (8/8) | 4.4 | 7% (2/27) | 4% (1/27) | 0 |
| few_shot | 100% (8/8) | 4.0 | 4% (1/24) | 0% (0/24) | 0 |
| five_step | 100% (8/8) | 4.5 | 4% (1/25) | 4% (1/25) | 0 |
| refined | 100% (8/8) | 4.6 | 4% (1/26) | 0% (0/26) | 0 |
| refined_v2 | 100% (8/8) | 4.5 | 4% (1/24) | 0% (0/24) | 0 |

## Per scenario (correct runs / total runs)

| Scenario | zero_shot | few_shot | five_step | refined | refined_v2 |
|---|---|---|---|---|---|
| H01_dns_with_weakish_signal | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| H02_isp_blamed_on_wifi | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| H03_public_dns_isp_down | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| H04_site_blocks_ping | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| H05_wrong_subnet_mask | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| H06_healthy_app_complaint | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| H07_wrong_gateway_no_hint | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| H08_adapter_off_blames_router | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |