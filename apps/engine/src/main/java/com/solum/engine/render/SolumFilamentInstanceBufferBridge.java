package com.solum.engine.render;

import com.google.android.filament.Engine;
import com.google.android.filament.RenderableManager;

import java.lang.reflect.Constructor;
import java.lang.reflect.Method;
import java.nio.Buffer;

/**
 * Fail-closed bridge to the R22 Android binding for Filament's native InstanceBuffer.
 *
 * <p>Reflection keeps the application buildable against the pinned R21 rollback AAR. No Java
 * emulation is allowed: when every exact R22 symbol is not present, {@link #isSupported()} is
 * false and callers must retain the transform-texture backend.</p>
 */
public final class SolumFilamentInstanceBufferBridge {
    private final Class<?> instanceBufferClass;
    private final Constructor<?> builderConstructor;
    private final Method builderBuild;
    private final Method setLocalTransforms;
    private final Method getInstanceCount;
    private final Method renderableInstances;
    private final Method destroyInstanceBuffer;

    public SolumFilamentInstanceBufferBridge() {
        Class<?> bufferClass = null;
        Constructor<?> constructor = null;
        Method build = null;
        Method setTransforms = null;
        Method count = null;
        Method instances = null;
        Method destroy = null;
        try {
            bufferClass = Class.forName(
                "com.google.android.filament.InstanceBuffer");
            Class<?> builderClass = Class.forName(
                "com.google.android.filament.InstanceBuffer$Builder");
            constructor = builderClass.getConstructor(int.class);
            build = builderClass.getMethod("build", Engine.class);
            setTransforms = bufferClass.getMethod(
                "setLocalTransforms", Buffer.class, int.class, int.class);
            count = bufferClass.getMethod("getInstanceCount");
            instances = RenderableManager.Builder.class.getMethod(
                "instances", int.class, bufferClass);
            destroy = Engine.class.getMethod("destroyInstanceBuffer", bufferClass);
        } catch (ReflectiveOperationException ignored) {
            bufferClass = null;
            constructor = null;
            build = null;
            setTransforms = null;
            count = null;
            instances = null;
            destroy = null;
        }
        instanceBufferClass = bufferClass;
        builderConstructor = constructor;
        builderBuild = build;
        setLocalTransforms = setTransforms;
        getInstanceCount = count;
        renderableInstances = instances;
        destroyInstanceBuffer = destroy;
    }

    public boolean isSupported() {
        return instanceBufferClass != null
            && builderConstructor != null
            && builderBuild != null
            && setLocalTransforms != null
            && getInstanceCount != null
            && renderableInstances != null
            && destroyInstanceBuffer != null;
    }

    public Object create(Engine engine, Buffer columnMajorTransforms, int count) {
        if (!isSupported()) {
            throw new IllegalStateException("filament_r22_instance_buffer_api_unavailable");
        }
        if (engine == null || columnMajorTransforms == null || count <= 0) {
            throw new IllegalArgumentException("instance_buffer_create_arguments_invalid");
        }
        try {
            Object builder = builderConstructor.newInstance(count);
            Object buffer = builderBuild.invoke(builder, engine);
            setLocalTransforms.invoke(buffer, columnMajorTransforms, count, 0);
            int actual = ((Number)getInstanceCount.invoke(buffer)).intValue();
            if (actual != count) {
                try { destroyInstanceBuffer.invoke(engine, buffer); }
                catch (ReflectiveOperationException ignored) { }
                throw new IllegalStateException(
                    "instance_buffer_count_mismatch_" + actual + "_" + count);
            }
            return buffer;
        } catch (ReflectiveOperationException error) {
            throw new IllegalStateException("instance_buffer_create_failed", error);
        }
    }

    public void attach(
            RenderableManager.Builder builder, int count, Object instanceBuffer) {
        if (!isSupported() || builder == null
                || !instanceBufferClass.isInstance(instanceBuffer)) {
            throw new IllegalArgumentException("instance_buffer_attach_arguments_invalid");
        }
        try {
            renderableInstances.invoke(builder, count, instanceBuffer);
        } catch (ReflectiveOperationException error) {
            throw new IllegalStateException("instance_buffer_attach_failed", error);
        }
    }

    /** Exact Java/native readback used by runtime acceptance; never trusts the requested count. */
    public int getInstanceCount(Object instanceBuffer) {
        if (!isSupported() || !instanceBufferClass.isInstance(instanceBuffer)) {
            throw new IllegalArgumentException("instance_buffer_readback_arguments_invalid");
        }
        try {
            return ((Number)getInstanceCount.invoke(instanceBuffer)).intValue();
        } catch (ReflectiveOperationException error) {
            throw new IllegalStateException("instance_buffer_readback_failed", error);
        }
    }

    public void destroy(Engine engine, Object instanceBuffer) {
        if (instanceBuffer == null) return;
        if (!isSupported() || engine == null
                || !instanceBufferClass.isInstance(instanceBuffer)) {
            throw new IllegalArgumentException("instance_buffer_destroy_arguments_invalid");
        }
        try {
            destroyInstanceBuffer.invoke(engine, instanceBuffer);
        } catch (ReflectiveOperationException error) {
            throw new IllegalStateException("instance_buffer_destroy_failed", error);
        }
    }
}
