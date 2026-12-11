package com.solum.engine;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.content.Intent;
import android.os.Bundle;
import android.view.View;
import android.widget.Button;
import android.widget.EditText;
import android.widget.SeekBar;

import com.solum.engine.environment.p63.SolumCelestialControlState;
import com.solum.engine.environment.p63.SolumUdsAuroraValues;

/** Self-contained real Android View instrumentation; no legacy android.test or external dependency. */
public final class P63CelestialControlsViewTest extends Instrumentation {
    @Override
    public void onStart() {
        new Thread(() -> {
            Bundle result = new Bundle();
            try {
                runViewRegression();
                result.putString("P63_VIEW_TEST", "PASS P63.10 exact UDS Sun/Cloud/Atmosphere controls; previous stage state migration; ten tabs; integrated Weather; circular color picker; Activity recreation restores shared state");
                finish(Activity.RESULT_OK, result);
            } catch (Throwable error) {
                result.putString("P63_VIEW_TEST", "FAIL " + error.getClass().getSimpleName() + " " + error.getMessage());
                finish(Activity.RESULT_CANCELED, result);
            }
        }, "p63-celestial-view-test").start();
    }

    private void runViewRegression() {
        String previousState = "{"
            + "\"schema\":\"solum.p63_10_2.sun_fx_state\","
            + "\"weatherDrivesSky\":true,"
            + "\"smartWeatherEnabled\":true,"
            + "\"udsExactCloudValues\":false,"
            + "\"udsSimulateRealStars\":true,"
            + "\"sunDiscVisibility\":0.09,"
            + "\"auroraEnabled\":true,"
            + "\"auroraIntensity\":0.85,"
            + "\"auroraScale\":4.6"
            + "}";
        getTargetContext().getSharedPreferences(
            "solum_engine_diagnostics", Context.MODE_PRIVATE).edit()
            .putString("p63_2a_celestial_state_json", previousState)
            .commit();
        Intent intent = new Intent();
        intent.setClassName(getTargetContext().getPackageName(), FilamentGlbPreviewActivity.class.getName());
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK);
        Activity activity = startActivitySync(intent);
        waitForIdleSync();
        SolumCelestialControlState migrated =
            ((FilamentGlbPreviewActivity)activity).getP63CelestialStateForTest();
        require(migrated != null
                && migrated.udsExactSunTrajectory
                && migrated.udsExactMoonTrajectory
                && migrated.udsExactStarValues
                && migrated.udsExactCloudValues
                && migrated.udsAtmosphereControlValues
                && !migrated.udsSimulateRealStars
                && !migrated.weatherDrivesSky
                && !migrated.smartWeatherEnabled
                && Math.abs(migrated.sunDiscVisibility - 1.0f) < 0.001f
                && Math.abs(migrated.udsAuroraIntensity
                    - SolumUdsAuroraValues.DEFAULT_INTENSITY) < 0.001f
                && Math.abs(migrated.udsAuroraTextureScale
                    - SolumUdsAuroraValues.DEFAULT_TEXTURE_SCALE) < 0.001f,
            "previous saved state did not migrate blocking modes and legacy Aurora values");
        String upgradedState = getTargetContext().getSharedPreferences(
            "solum_engine_diagnostics", Context.MODE_PRIVATE)
            .getString("p63_2a_celestial_state_json", "");
        require(upgradedState.contains("solum.p63_10_3.uds_environment_state"),
            "previous saved state schema was not upgraded in place");
        View quickContent = tagged(activity, "p63.tab.content.quick", View.class);
        View atmosphereContent = tagged(activity, "p63.tab.content.atmosphere", View.class);
        View sunContent = tagged(activity, "p63.tab.content.sun", View.class);
        View moonContent = tagged(activity, "p63.tab.content.moon", View.class);
        View starsContent = tagged(activity, "p63.tab.content.stars", View.class);
        View cloudsContent = tagged(activity, "p63.tab.content.clouds", View.class);
        View weatherContent = tagged(activity, "p63.tab.content.weather", View.class);
        View cameraContent = tagged(activity, "p63.tab.content.camera", View.class);
        View postFxContent = tagged(activity, "p63.tab.content.postfx", View.class);
        View debugContent = tagged(activity, "p63.tab.content.debug", View.class);
        require(quickContent.getVisibility() == View.VISIBLE, "Quick must be the default inner tab");
        require(atmosphereContent.getVisibility() == View.GONE && sunContent.getVisibility() == View.GONE
            && moonContent.getVisibility() == View.GONE && starsContent.getVisibility() == View.GONE
            && cloudsContent.getVisibility() == View.GONE && weatherContent.getVisibility() == View.GONE
            && cameraContent.getVisibility() == View.GONE
            && postFxContent.getVisibility() == View.GONE
            && debugContent.getVisibility() == View.GONE, "only Quick may be visible by default");
        Button sunTab = tagged(activity, "p63.tab.sun", Button.class);
        runOnMainSync(sunTab::performClick);
        waitForIdleSync();
        require(sunContent.getVisibility() == View.VISIBLE && quickContent.getVisibility() == View.GONE,
            "tabs switch correctly");
        Button openSunFx = tagged(activity, "p63.sun.open_postfx", Button.class);
        runOnMainSync(openSunFx::performClick);
        waitForIdleSync();
        View sceneFlareAdapter = tagged(
            activity, "p63.postfx.scene_flare_adapter.content", View.class);
        require(postFxContent.getVisibility() == View.VISIBLE
                && sunContent.getVisibility() == View.GONE
                && sceneFlareAdapter.getVisibility() == View.VISIBLE,
            "Sun tab did not open visible advanced runtime Sun FX controls");
        runOnMainSync(sunTab::performClick);
        waitForIdleSync();
        tagged(activity, "p63.quick.focus_sun", Button.class);
        tagged(activity, "p63.quick.focus_moon", Button.class);
        tagged(activity, "p63.camera.overview", Button.class);
        tagged(activity, "p63.camera.materials", Button.class);
        tagged(activity, "p63.camera.horizon", Button.class);
        tagged(activity, "p63.camera.under_roof", Button.class);
        tagged(activity, "p63.camera.zoom_in", Button.class);
        tagged(activity, "p63.camera.zoom_out", Button.class);
        Button cameraTab = tagged(activity, "p63.tab.camera", Button.class);
        Button zoomIn = tagged(activity, "p63.camera.zoom_in", Button.class);
        Button zoomOut = tagged(activity, "p63.camera.zoom_out", Button.class);
        runOnMainSync(cameraTab::performClick);
        waitForIdleSync();
        float initialDistance = ((FilamentGlbPreviewActivity)activity).getP63CameraDistanceForTest();
        runOnMainSync(zoomOut::performClick);
        waitForIdleSync();
        float zoomedOutDistance = ((FilamentGlbPreviewActivity)activity).getP63CameraDistanceForTest();
        require(zoomedOutDistance > initialDistance, "Zoom - button did not increase camera distance");
        runOnMainSync(zoomIn::performClick);
        waitForIdleSync();
        require(((FilamentGlbPreviewActivity)activity).getP63CameraDistanceForTest() < zoomedOutDistance,
            "Zoom + button did not decrease camera distance");
        runOnMainSync(sunTab::performClick);
        waitForIdleSync();
        SeekBar slider = tagged(activity, "p63.slider.uds_sun_light_intensity_·_lux", SeekBar.class);
        EditText exact = tagged(activity, "p63.numeric.uds_sun_light_intensity_·_lux", EditText.class);
        Button apply = tagged(activity, "p63.numeric.apply.uds_sun_light_intensity_·_lux", Button.class);
        runOnMainSync(() -> { exact.setText("7.5"); apply.performClick(); });
        waitForIdleSync();
        int exactProgress = slider.getProgress();
        require(exactProgress > 0 && exactProgress < slider.getMax(),
            "numeric Apply did not synchronize exact UDS Sun Light slider thumb");

        Button udsNoon = tagged(activity, "p63.sun_preset.uds_noon", Button.class);
        runOnMainSync(udsNoon::performClick);
        waitForIdleSync();
        require(slider.getProgress() < exactProgress,
            "UDS Noon preset did not restore the extracted 5 lux default");

        Button reset = tagged(activity, "p63.sun_reset", Button.class);
        runOnMainSync(reset::performClick);
        waitForIdleSync();
        require(slider.getProgress() < exactProgress,
            "Sun reset did not restore the extracted UDS light default");

        SeekBar discSlider = tagged(activity, "p63.slider.uds_sun_disk_intensity", SeekBar.class);
        EditText discExact = tagged(activity, "p63.numeric.uds_sun_disk_intensity", EditText.class);
        Button discApply = tagged(activity, "p63.numeric.apply.uds_sun_disk_intensity", Button.class);
        runOnMainSync(() -> { discExact.setText("7.5"); discApply.performClick(); });
        waitForIdleSync();
        int discProgress = discSlider.getProgress();
        require(discProgress > 0 && discProgress < discSlider.getMax()
                && discExact.getText().toString().startsWith("7.5"),
            "exact UDS Sun Disk Intensity did not reach state and slider");
        runOnMainSync(() -> { discExact.setText("Infinity"); discApply.performClick(); });
        waitForIdleSync();
        require(discExact.getText().toString().startsWith("7.5")
                && discSlider.getProgress() == discProgress,
            "non-finite UDS Sun Disk Intensity did not keep the prior finite value");

        Button color = tagged(activity, "p63.color.open.sun", Button.class);
        runOnMainSync(color::performClick);
        waitForIdleSync();
        P63HsvColorPickerDialog dialog = ((FilamentGlbPreviewActivity)activity).getP63ColorPickerDialogForTest();
        require(dialog != null && dialog.isShowing(), "Sun color picker did not open");
        runOnMainSync(() -> { dialog.setHueForTest(180.0f); dialog.setSaturationValueForTest(1.0f, 1.0f); dialog.applyDraftForTest(); });
        waitForIdleSync();
        require(color.getText().toString().contains("#00FFFF"), "color picker Apply did not update Sun state/preview button");
        runOnMainSync(color::performClick);
        waitForIdleSync();
        P63HsvColorPickerDialog resetDialog = ((FilamentGlbPreviewActivity)activity).getP63ColorPickerDialogForTest();
        runOnMainSync(() -> { resetDialog.setHueForTest(300.0f); resetDialog.setSaturationValueForTest(1.0f, 1.0f); resetDialog.resetDraftForTest(); resetDialog.applyDraftForTest(); });
        waitForIdleSync();
        require(color.getText().toString().contains("#FFFFFF"),
            "color picker Reset did not restore the Sun default");

        Button cloudsTab = tagged(activity, "p63.tab.clouds", Button.class);
        runOnMainSync(cloudsTab::performClick);
        waitForIdleSync();
        SeekBar cloudCoverage = tagged(activity, "p63.slider.uds_cloud_coverage", SeekBar.class);
        EditText cloudCoverageExact = tagged(activity, "p63.numeric.uds_cloud_coverage", EditText.class);
        Button cloudCoverageApply = tagged(activity, "p63.numeric.apply.uds_cloud_coverage", Button.class);
        runOnMainSync(() -> { cloudCoverageExact.setText("7.2"); cloudCoverageApply.performClick(); });
        waitForIdleSync();
        int cloudPersistedProgress = cloudCoverage.getProgress();
        require(cloudPersistedProgress == 72
                && cloudCoverageExact.getText().toString().startsWith("7.2"),
            "exact UDS Cloud Coverage did not reach state and slider");
        Button mediumQuality = tagged(activity, "p63.cloud_quality.medium", Button.class);
        runOnMainSync(mediumQuality::performClick);
        waitForIdleSync();

        Button weatherTab = tagged(activity, "p63.tab.weather", Button.class);
        runOnMainSync(weatherTab::performClick);
        waitForIdleSync();
        require(weatherContent.getVisibility() == View.VISIBLE,
            "Weather tab did not expose integrated controls");
        tagged(activity, "p63.weather.preset.clear_skies", Button.class);
        tagged(activity, "p63.weather.preset.rain_thunderstorm", Button.class);
        tagged(activity, "p63.weather.trigger_lightning", Button.class);
        tagged(activity, "p63.slider.weather_transition_seconds", SeekBar.class);
        tagged(activity, "p63.slider.rain", SeekBar.class);

        Button atmosphereTab = tagged(activity, "p63.tab.atmosphere", Button.class);
        runOnMainSync(atmosphereTab::performClick);
        waitForIdleSync();
        require(atmosphereContent.getVisibility() == View.VISIBLE,
            "Atmosphere tab did not expose analytic scattering controls");
        SeekBar atmosphereMie = tagged(
            activity, "p63.slider.uds_mie_scattering_scale_multiplier", SeekBar.class);
        EditText atmosphereMieExact = tagged(
            activity, "p63.numeric.uds_mie_scattering_scale_multiplier", EditText.class);
        Button atmosphereMieApply = tagged(
            activity, "p63.numeric.apply.uds_mie_scattering_scale_multiplier", Button.class);
        runOnMainSync(() -> {
            atmosphereMieExact.setText("2.4");
            atmosphereMieApply.performClick();
        });
        waitForIdleSync();
        int atmospherePersistedProgress = atmosphereMie.getProgress();
        require(atmospherePersistedProgress == 240
                && atmosphereMieExact.getText().toString().startsWith("2.4"),
            "exact UDS Atmosphere Mie multiplier did not reach state and slider");
        SeekBar atmosphereSaturation = tagged(
            activity, "p63.slider.uds_saturation", SeekBar.class);
        EditText atmosphereSaturationExact = tagged(
            activity, "p63.numeric.uds_saturation", EditText.class);
        Button atmosphereSaturationApply = tagged(
            activity, "p63.numeric.apply.uds_saturation", Button.class);
        runOnMainSync(() -> {
            atmosphereSaturationExact.setText("0.35");
            atmosphereSaturationApply.performClick();
        });
        waitForIdleSync();
        int atmosphereSaturationPersistedProgress = atmosphereSaturation.getProgress();
        require(atmosphereSaturationPersistedProgress == 35
                && atmosphereSaturationExact.getText().toString().startsWith("0.35"),
            "exact UDS global Saturation did not reach state and slider");

        Button moonTab = tagged(activity, "p63.tab.moon", Button.class);
        runOnMainSync(moonTab::performClick);
        waitForIdleSync();
        tagged(activity, "p63.slider.uds_moon_texture_intensity_(day)", SeekBar.class);
        SeekBar moonNight = tagged(
            activity, "p63.slider.uds_moon_texture_intensity_(night)", SeekBar.class);
        EditText moonNightExact = tagged(
            activity, "p63.numeric.uds_moon_texture_intensity_(night)", EditText.class);
        Button moonNightApply = tagged(
            activity, "p63.numeric.apply.uds_moon_texture_intensity_(night)", Button.class);
        runOnMainSync(() -> {
            moonNightExact.setText("0.9");
            moonNightApply.performClick();
        });
        waitForIdleSync();
        int moonNightPersistedProgress = moonNight.getProgress();
        require(moonNightPersistedProgress == 90
                && moonNightExact.getText().toString().startsWith("0.9"),
            "exact UDS Moon night texture intensity did not reach state and slider");
        SeekBar moonGlowScale = tagged(
            activity, "p63.slider.uds_moon_glow_scale", SeekBar.class);
        EditText moonGlowScaleExact = tagged(
            activity, "p63.numeric.uds_moon_glow_scale", EditText.class);
        Button moonGlowScaleApply = tagged(
            activity, "p63.numeric.apply.uds_moon_glow_scale", Button.class);
        runOnMainSync(() -> {
            moonGlowScaleExact.setText("1.5");
            moonGlowScaleApply.performClick();
        });
        waitForIdleSync();
        int moonGlowScalePersistedProgress = moonGlowScale.getProgress();
        require(moonGlowScalePersistedProgress == 150
                && moonGlowScaleExact.getText().toString().startsWith("1.5"),
            "exact UDS Moon Glow Scale did not reach state and slider");

        Button starsTab = tagged(activity, "p63.tab.stars", Button.class);
        runOnMainSync(starsTab::performClick);
        waitForIdleSync();
        Button starColor = tagged(activity, "p63.color.open.stars", Button.class);
        runOnMainSync(starColor::performClick);
        waitForIdleSync();
        P63HsvColorPickerDialog starDialog = ((FilamentGlbPreviewActivity)activity).getP63ColorPickerDialogForTest();
        require(starDialog != null && starDialog.isShowing(), "Star color wheel did not open");
        runOnMainSync(() -> { starDialog.setHueForTest(120.0f); starDialog.setSaturationValueForTest(1.0f, 1.0f); starDialog.applyDraftForTest(); });
        waitForIdleSync();
        require(starColor.getText().toString().contains("#00FF00"), "Star color wheel did not update state");

        runOnMainSync(() -> { exact.setText("6.5"); apply.performClick(); });
        waitForIdleSync();
        int persistedProgress = slider.getProgress();
        runOnMainSync(activity::finish);
        waitForIdleSync();
        Activity recreated = startActivitySync(intent);
        waitForIdleSync();
        SeekBar restored = tagged(recreated, "p63.slider.uds_sun_light_intensity_·_lux", SeekBar.class);
        require(restored.getProgress() == persistedProgress,
            "Activity recreation did not restore exact UDS Sun state/thumb");
        SeekBar restoredCloud = tagged(recreated, "p63.slider.uds_cloud_coverage", SeekBar.class);
        require(restoredCloud.getProgress() == cloudPersistedProgress,
            "Activity recreation did not restore exact UDS Cloud state/thumb");
        SeekBar restoredAtmosphere = tagged(
            recreated, "p63.slider.uds_mie_scattering_scale_multiplier", SeekBar.class);
        require(restoredAtmosphere.getProgress() == atmospherePersistedProgress,
            "Activity recreation did not restore exact UDS Atmosphere state/thumb");
        SeekBar restoredAtmosphereSaturation = tagged(
            recreated, "p63.slider.uds_saturation", SeekBar.class);
        require(restoredAtmosphereSaturation.getProgress()
                == atmosphereSaturationPersistedProgress,
            "Activity recreation did not restore exact UDS Saturation state/thumb");
        SeekBar restoredMoonNight = tagged(
            recreated, "p63.slider.uds_moon_texture_intensity_(night)", SeekBar.class);
        require(restoredMoonNight.getProgress() == moonNightPersistedProgress,
            "Activity recreation did not restore exact UDS Moon texture intensity/thumb");
        SeekBar restoredMoonGlowScale = tagged(
            recreated, "p63.slider.uds_moon_glow_scale", SeekBar.class);
        require(restoredMoonGlowScale.getProgress() == moonGlowScalePersistedProgress,
            "Activity recreation did not restore exact UDS Moon Glow Scale/thumb");
        runOnMainSync(recreated::finish);
    }

    private static <T extends View> T tagged(Activity activity, String tag, Class<T> type) {
        View value = activity.getWindow().getDecorView().findViewWithTag(tag);
        require(value != null, "missing tagged View " + tag);
        return type.cast(value);
    }

    private static void require(boolean value, String message) {
        if (!value) throw new AssertionError(message);
    }
}
