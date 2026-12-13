# Issue #882 — component-level licensing evidence increment

Linux v7.0 source header review:
| Component | Exact source identity | Observed declaration |
|---|---|---|
| peak_usb core | drivers/net/can/usb/peak_usb/pcan_usb_core.c, blob cf48bb26d46d233a6479df7cd619ea4d59102923 | GPL-2.0-only |
| kvaser_usb core | drivers/net/can/usb/kvaser_usb/kvaser_usb_core.c, blob d0a2a2a33c1c8472b1fcdbae570d49a18278f208 | GPL-2.0 |

Source: https://github.com/torvalds/linux/tree/v7.0/drivers/net/can/usb . These observations cover two files only, not a kernel binary, entire module or firmware. Selected candidate uses standard Linux SocketCAN without vendor SDKs. Default distribution of any new vendor packages remains denied pending #812 review.

| Package family | Review scope | Local/funded use | Redistribution / CI / kit |
|---|---|---|---|
| PCAN-Linux | exact driver, utilities, license and firmware | HOLD | HOLD |
| PCAN-Basic | library, examples, hardware terms | HOLD | HOLD |
| PLIN-Linux 1.4.1 (published candidate, not latest claim) | driver, utility, library, binding conflict | HOLD | HOLD |
| Windows PLIN-API | separate SDK/driver/license | HOLD | HOLD |
| Kvaser Linux SDK | driver, CANlib, LINlib, examples and firmware separately | HOLD | HOLD |
| Upstream kernel drivers | exact kernel config/build, full source/license inventory | HOLD pending bench admission | HOLD pending distribution review |

Vendor references: https://www.peak-system.com/about-peak/news/plin-linux-driver-1-4-1/ ; https://www.peak-system.com/fileadmin/media/linux/lin.php ; https://kvaser.com/linux-drivers-and-sdk/ ; https://kvaser.com/canlib-webhelp/page_license_and_copyright.htm . Public availability is not permission for all use or redistribution. No binary or EULA accepted. Exact downloaded version/hash, notices, reviewer disposition, installation conflicts and independent physical LIN remain open. No vendor library added to default CI.
