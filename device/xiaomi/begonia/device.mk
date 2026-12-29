# SPDX-License-Identifier: Apache-2.0
PRODUCT_SHIPPING_API_LEVEL := 29
# Whether system and vendor sit in `super` or on their own partitions is decided at run time by recovery.fstab.
PRODUCT_USE_DYNAMIC_PARTITIONS := true
PRODUCT_BUILD_SUPER_PARTITION := false
PRODUCT_CHARACTERISTICS := nosdcard
PRODUCT_PACKAGES += fastbootd
