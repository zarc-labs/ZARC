# Expanded VHAL observations and read-only provider boundary

Candidate trace ZARC-HOST-004. The selected global FLOAT mapping extends the
existing speed and odometer projection with fuel capacity/level, nominal and
current EV battery capacity, battery energy level, signed instantaneous charge
rate and exterior temperature. IDs, units and access are pinned to AOSP
android-14.0.0_r11 VehicleProperty.aidl (blob
d9c6de7ef925ab7bac19ca2daca5f4d07315400a):
https://android.googlesource.com/platform/hardware/interfaces/+/refs/tags/android-14.0.0_r11/automotive/vehicle/aidl_property/android/hardware/automotive/vehicle/VehicleProperty.aidl

The read-only provider session checks an externally pinned selected-property
manifest, provider/interface declaration, lifecycle epochs, freshness and
contradictory samples. Failed reads suppress values; failed initialization
requires cleanup before a new epoch. No write operation or authority exists.
It is an adapter contract, not an Android Binder backend. Actual Android service
permissions, native AIDL integration, power-state semantics, cross-property
consistency policy, independent interoperability and acceptance remain open.
