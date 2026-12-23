# First S1 seal: independent oracle (Q)
Role: native Dot Q; engineering review only. BASE d6e7b59e67e9f8a1984792f391bbfd8f99fddef1. PLAN 50b843bff65b5b99631a71db1e464a3f193c5a14. S0 41138906284d7be87189c7ae2378dac0fd30b575. **Complete frozen S1 implementation and inputs: 2d16a8a76cfa3a2ac51c000e78f933ecd22cdb37.** No N implementation or outputs reviewed. Do not run receipt contents. Use the verified files of that commit, not branch HEAD for S1. The raw case file is public and does not include ground truth. Do not use archive capacities as native input. UTF-8 text, LF terminated, nm for the analyst and contract tables and m for R6.

Replay from that frozen tree (stdlib Python 3, isolated, no networking or bytecode):
```
python3 -IB scripts/r16_oracle.py r6
python3 -IB scripts/r16_oracle.py expected --input docs/R16/Q/cases.txt
python3 -IB scripts/r16_oracle.py oracle --input docs/R16/Q/cases.txt
python3 -IB tests/test_r16_oracle.py -v
```
The three stdout tables match r6.tsv, expected.txt, oracle.tsv respectively. CLI with expected accepts the identical bytes on stdin if --input is omitted and pipes nothing to any online runtime. Test run: 5/5. 12 contract rows in original ID order: 2 PASS, 2 FAIL, 5 UNKNOWN, 3 REJECT. S0: 6/6 reconstructed, 2 historical non-mesh controls excluded and separately accounted. Exact oracle identifies one extra PASS in the conservative overlap; not a contract PASS. No S2 assertions in this seal.

SHA-256 (frozen version, raw bytes):
```
81e3a88cdc3bf05ce91b00c58db38d72f3886d680078a6cfe07faf1fdcafedd7  docs/results_reuse/r6_live.json
28254d552165cc2a9d9cb27960e2c5f74de384ec957b96d1716350c88e2d50a2  scripts/r16_oracle.py
8c32cfdaf53ab5d9c51c2c2d313097662cf69dfd851b831941ec551c32622d4c  tests/test_r16_oracle.py
acd286a71efb1a79781c450333a160369d8098be2942b77ff379f34938e6ef4a  docs/R16/Q/PLAN.md
b2b2a3f9d52c56c8b50872b65239de344753286b01905b20a95ef97e22c575a9  docs/R16/Q/r6.tsv
5b1e8a36c9016d2f279fdb55cc354d79898d199e172faf60d51f508ade7927e0  docs/R16/Q/cases.txt
41251fa6ca12f982f581dd8ff431102efd36986075e46cafd1b0015f4f534905  docs/R16/Q/expected.txt
615bd94c325947e1774eb97b49675dcbe4856a5ae64d746cbdc3bfd55579e41a  docs/R16/Q/oracle.tsv
b98167fe56c339169a2136389980d59f168d26e34216215397cf9115e9e55ad2  docs/R16/Q/PROOF.md
```
