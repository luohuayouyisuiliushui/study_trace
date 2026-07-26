# Audit Known-Change Ledger

This ledger is the reference for changes made by the 2026-07-24 audit workflow.

| File | Known state | SHA-256 |
|---|---|---|
| `TODO.md` | User baseline before planning | `20A20CBFF3C20EC6E1CB1E9C3398ED3AD6D8D0BB6910B4D722260ECF1981A411` |
| `AUDIT_RECORD.md` | Created by audit | `1FF1B15C9E1603B1B38E20C936855CBB3232B943B43D75DDA7BAD17619AD26CA` |
| `MODULES.md` | Created by audit | `274E3CAFE5CDD94FF364D411D1B8E93858C3F910AC4B1F082E0C12626814B3ED` |
| `TODO.md` | Replaced by frozen audit plan | `7BC2A7A35E9ED9E16EE353E6E99805EE6527D61114FDC4CFC934F7B4DB5724FD` |

Before every implementation write, compare the target file with the latest known state or re-read and merge unknown content. Completed-task evidence and final file hashes are appended to `FINAL_REPORT.md`.

## Implementation updates

| Task | File | Known state | SHA-256 |
|---|---|---|---|
| M-1 | `study_trace/gui.py` | Agent-modified after preserving existing user changes | `466FC0CDDE02F2D760F9F3CA6D4622B8DDE4BCE74E7629B18A3B669F75D673D9` |
| M-1 | `tests/test_gui.py` | Created by agent | `D50AE49A0DBF3D33C3A36E358DC869BC55B9474E3C4CA1130951CDFC3903F90D` |
| M-2 | `study_trace/status_md.py` | Agent-modified after preserving existing user changes | `524BE695E80F7A51F46B5430BF57CDF9C56E107B1F4721C2B07C9653E5C29F29` |
| M-2 | `tests/test_status_md.py` | Agent-modified after preserving existing user changes | `94731327CDD13007E1ED6D8CDFD57357C7F205A3F9DED46DBD6F1CE9267A2878` |
| M-3 | `study_trace/plan_progress.py` | Agent-modified after preserving existing user changes | `7227A1706C86DE99496437AE591C4D25E98E7881AB70813AE4598B540A90BAAE` |
| M-3 | `tests/conftest.py` | Agent-modified after preserving existing user changes | `143F814EEDF457329299F18416F667EB3597AFBF7899C3F08F3E8AD02D31D5F4` |
| M-3 | `tests/test_plan_progress.py` | Agent-modified after preserving existing user changes | `1FB009D32003592370529C1400D99609515FD369340D58D6F8544BECB813D195` |
| M-4 | `study_trace/analyze.py` | Agent-modified after preserving existing user changes | `817D0ED5EB242276A008369AE48F950719AEB42BC6168AC033AE007B1E9562BB` |
| M-4 | `tests/test_analyze.py` | Agent-modified after preserving existing user changes | `560672BB151597622681B0CA06D37CC932982E8C3854043B5493A9DD0BB0C775` |
| M-4 | `tests/test_analyze_extra.py` | Agent-modified after preserving existing user changes | `DFC8B8B8D2DBEDD64479B1297CCA1591282F67DC9ECACB2D9F8EA98699185288` |
| L-1 | `analyze.bat` | Agent-modified after preserving existing user changes | `482076F7826E8D1308DF3D84D2D22FF2E34B4174B681C675BB91059A0BF610D0` |
| L-1 | `README.md` | Agent-modified after preserving existing user changes | `5CDEBAE6E42673AF95B8B733985DBAA67744158C1659508E62A3C90A7386603C` |
| L-1 | `USAGE.md` | Agent-modified after preserving existing user changes | `0723201AFB172A8C49A5F7DDDF43C505D0203E1EC30BAE302D9183E3CA9CD777` |
| L-2 | `tests/check_integration_raw.py` | Agent-modified after preserving existing user changes | `C50093659C3598F0F16ECF2AC6E545AD512D48FB7B65FA31739AFC907AACAADC` |
| Archive | `TODO.md` | Agent-maintained completion archive | `EC732D90FB866E94B5FF9CBC1002A30D01234E2FCD58B0099316A93EF104BF18` |
| Archive | `FINAL_REPORT.md` | Created by agent | `A53FC41ABA35F069CE449B28BFBE8536AB112A26B5715BBB23B317B1B0217767` |

## Test-created artifact ledger

| Identifier | Created by | Must clean | Reconciliation |
|---|---|---|---|
| `C:\Users\wjl14\AppData\Local\Temp\study_trace_m4_cli_kj5c01hs` | M-4 isolated CLI summary | Yes | Removed by `TemporaryDirectory`; confirmed absent after the outer UTF-8 decoding check failed. |
| `C:\Users\wjl14\AppData\Local\Temp\study_trace_m4_cli_cpu2oz6p` | M-4 isolated CLI summary retry | Yes | Removed by `TemporaryDirectory`; script printed `TEST_ROOT_REMOVED=True`. |
| `C:\Users\wjl14\AppData\Local\Temp\study_trace_raw_integration_666ij508` | L-2 standalone integration script | Yes | Script printed `TEST_TEMP_ROOT_CLEANUP=confirmed`; caller confirmed the reported path was absent. |
| `C:\Users\wjl14\AppData\Local\Temp\study_trace_raw_integration_73whuzrb` | L-2 final standalone integration run | Yes | Script printed `TEST_TEMP_ROOT_CLEANUP=confirmed`; caller confirmed the reported path was absent. |
