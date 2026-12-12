package android.content.res;

import java.io.InputStream;

/** Host compile shim. ParityEnv reads the environment JSON from disk. */
public abstract class AssetManager {
    public static final int ACCESS_STREAMING = 2;

    public InputStream open(String path) {
        throw new UnsupportedOperationException("Android assets are unavailable on the host");
    }

    public InputStream open(String path, int mode) {
        return open(path);
    }
}
