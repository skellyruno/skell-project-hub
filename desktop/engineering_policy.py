"""Reviewed contract snapshot from SkellCore c36b45fc31f1c293cc56f083a78d08bc61b6c233.
Checked against the pinned actual producer/consumer in CI. No runtime download.
"""
DSP=("SkellCoreAdlibFXTests","SkellCoreTests","SkellCoreIntegrationsTests",
     "SkellCoreMultirateTests","SkellCoreLowCpuSafetyTests","SkellCoreLimiterParityTests",
     "SkellCoreCachedParametersTests","SkellCoreHostLifecycleTests","SkellCoreLiveEngineTests",
     "SkellWorldProtocolTests","SkellWorldMusicalTests","SkellCoreLocalTuningTests")
LICENSE=("SkellCoreLicenseTests","SkellCoreDeviceLicenseTests","SkellCoreActivationProofTests",
         "SkellCoreUpdateTests","SkellCoreUpdateCacheTests")
WINDOWS=("SkellCoreWindowsDeviceTests","SkellCoreWindowsStorageTests")
LANES={"dsp-linux":DSP,"dsp-windows":DSP,"dsp-sanitizers":DSP,
       "license-linux":LICENSE,"license-windows":LICENSE+WINDOWS}
HUB_REFERENCE={"commit":"fa787efddcc14cecd24cedc5b8dc4a295ae63549","run":49547677221}
HUB_CASES={
 "receipt_write_failure":("race","skellyhub",("TestUninstallHandlerRollsBackReceiptWhenSettingsCannotBeSaved",)),
 "settings_preservation":("race","skellyhub",("TestCorruptSettingsAreBackedUpBeforeRecovery",)),
 "rollback_integrity":("race","skellyhub",("TestExplicitRollbackInstallationAndReceiptFailure",)),
 "activation_interruption":("race","skellyhub/core",("TestInterruptedApplicationActivationProcess",)),
 "startup_failure":("race","skellyhub/core",("TestApplicationSelectionHealthFailureAndRecovery","TestApplicationSelectionHealthFailureAndRecovery/failure","TestApplicationSelectionHealthFailureAndRecovery/timeout","TestActualStagedApplicationLaunchHealth")),
 "authorization_and_tamper":("race","skellyhub/core",("TestApplicationSelectionHealthFailureAndRecovery","TestApplicationSelectionHealthFailureAndRecovery/withdrawn","TestApplicationSelectionHealthFailureAndRecovery/corrupt")),
 "retry_quarantine":("race","skellyhub/core",("TestRetryLedgerSurvivesAnotherFailureAndHistoryEviction","TestRetryLedgerCapacityAndLegacyImport")),
 "verified_reconstruction":("race","skellyhub/core",("TestReconstructExactSelectedApplication","TestRepairRejectsPendingAndWrongManifest","TestRecoveryAdviceVerifiedSources")),
 "self_healing":("race","skellyhub/core",("TestSelfHealingTransaction","TestSelfHealingTransaction/healthy","TestSelfHealingTransaction/startup","TestSelfHealingTransaction/authorization","TestSelfHealingTransaction/tamper","TestSelfHealingTransaction/interrupted","TestHealthyApplicationDoesNotRepair")),
 "contained_startup":("race","skellyhub/core",("TestWindowsStartupContainment",)),
 "exact_hub_version":("actual_hub","skellyhub/core",("TestActualHubStartupProbe",)),
}
# Reviewable engineering transfer, not equivalence or proof of a product fix.
# Every destination obligation needs its own actual native result.
TRANSFER={
 "lifecycle_failure_isolation":{"hub":["startup_failure","contained_startup"],"core":["SkellCoreHostLifecycleTests","SkellCoreLiveEngineTests"],"remaining":"physical_DAW_lifecycle"},
 "bounded_background_work":{"hub":["retry_quarantine"],"core":["SkellCoreUpdateCacheTests","SkellCoreLowCpuSafetyTests"],"remaining":"physical_DAW_deadlines_and_unload"},
 "identity_and_authorization":{"hub":["rollback_integrity","authorization_and_tamper","exact_hub_version"],"core":["SkellCoreLicenseTests","SkellCoreDeviceLicenseTests","SkellCoreActivationProofTests","SkellCoreUpdateTests"],"remaining":"production_release_and_hardware_trust"},
 "state_preservation":{"hub":["receipt_write_failure","settings_preservation","activation_interruption","verified_reconstruction","self_healing"],"core":["SkellCoreCachedParametersTests"],"remaining":"actual_plugin_saved_state_migration_and_install_recovery"},
}
