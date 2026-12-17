# 自动生成的补丁脚本

共 16 个文件、24 处插入点。

用法：

```bash
export SMALI_DIR=/path/to/smali_out
python3 apply_all.py
```

这些脚本由 `gen_patches.py` 从打过补丁的 smali 中自动提取，
锚点为插入位置处的原始代码片段，可重复执行（已打过补丁的会跳过）。

| 文件 | 补丁脚本 | 插入点数 |
|---|---|---|
| `smali_classes3/com/example/xyp/XypApplication.smali` | `patch_smali_classes3_com_example_xyp_XypApplication.py` | 2 |
| `smali_classes3/com/example/xyp/util/StepSensorManager.smali` | `patch_smali_classes3_com_example_xyp_util_StepSensorManager.py` | 1 |
| `smali_classes3/com/example/xyp/location/LocationForegroundService$startForegroundLocation$1.smali` | `patch_smali_classes3_com_example_xyp_location_LocationForegroundService_startForegroundLocation_1.py` | 1 |
| `smali_classes3/com/example/xyp/location/LocationManager$locationListener$1.smali` | `patch_smali_classes3_com_example_xyp_location_LocationManager_locationListener_1.py` | 1 |
| `smali_classes3/com/example/xyp/location/TrackRecorder.smali` | `patch_smali_classes3_com_example_xyp_location_TrackRecorder.py` | 2 |
| `smali_classes3/com/example/xyp/location/LocationForegroundService.smali` | `patch_smali_classes3_com_example_xyp_location_LocationForegroundService.py` | 2 |
| `smali_classes3/com/example/xyp/location/LocationManager.smali` | `patch_smali_classes3_com_example_xyp_location_LocationManager.py` | 3 |
| `smali_classes3/com/example/xyp/location/AppLocation.smali` | `patch_smali_classes3_com_example_xyp_location_AppLocation.py` | 2 |
| `smali_classes3/com/example/xyp/network/campus/run/CampusRunCoreManager.smali` | `patch_smali_classes3_com_example_xyp_network_campus_run_CampusRunCoreManager.py` | 1 |
| `smali_classes3/com/example/xyp/fence/FenceManager.smali` | `patch_smali_classes3_com_example_xyp_fence_FenceManager.py` | 1 |
| `smali_classes3/com/campus/run/MainActivity.smali` | `patch_smali_classes3_com_campus_run_MainActivity.py` | 2 |
| `smali_classes3/com/campus/run/SunshineRunFeatureKt$RunTrackingFeature$12$13$1$2$verifyResult$1$1.smali` | `patch_smali_classes3_com_campus_run_SunshineRunFeatureKt_RunTrackingFeature_12_13_1_2_verifyResult_1_1.py` | 1 |
| `smali_classes3/com/campus/run/OfflineFaceVerifierKt.smali` | `patch_smali_classes3_com_campus_run_OfflineFaceVerifierKt.py` | 2 |
| `smali_classes3/com/campus/run/SunshineRunFeatureKt$PreRunFaceGate$5$1$1$2$identityResult$1$1.smali` | `patch_smali_classes3_com_campus_run_SunshineRunFeatureKt_PreRunFaceGate_5_1_1_2_identityResult_1_1.py` | 1 |
| `smali_classes3/com/campus/run/SunshineRunFeatureKt$RunTrackingFeature$12$10$1$1$identityResult$1$1.smali` | `patch_smali_classes3_com_campus_run_SunshineRunFeatureKt_RunTrackingFeature_12_10_1_1_identityResult_1_1.py` | 1 |
| `smali_classes3/com/campus/run/SunshineRunFeatureKt$RunTrackingFeature$12$13$1$2.smali` | `patch_smali_classes3_com_campus_run_SunshineRunFeatureKt_RunTrackingFeature_12_13_1_2.py` | 1 |
