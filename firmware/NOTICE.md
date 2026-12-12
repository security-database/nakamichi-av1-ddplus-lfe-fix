# Firmware notice

`Nakamichi AV1_v1_520265_20150330.upg` is the official Nakamichi AV1 firmware V1.52.02.65, as publicly
distributed by Nakamichi (`Nakamichi_Latest_Firmware.zip`). It remains the property of its owners.

`Nakamichi AV1_v1_520265_LFEFIX.upg` is the same file with one byte changed in the MCU section
(`0x080384C4`: `01` → `11`). It can be regenerated from the official file with `make_lfefix.py`.

They are provided only so the fix can be verified and reproduced. They are not covered by this repository's
MIT license. No warranty: flash at your own risk.

```
b133abd27c1e7e1d1992f0bab650ce9c2fe3dbdfccb313177ca44fcad9e9c397  Nakamichi AV1_v1_520265_20150330.upg
b82ee64e722795d1ce6b758887ed1897d7454ba2cdac47f49f04ef2fa3de4ce5  Nakamichi AV1_v1_520265_LFEFIX.upg
```
