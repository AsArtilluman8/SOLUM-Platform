import com.solum.engine.creator.SolumGameplayCore;

public final class CreatorNativeUnavailableTest {
    public static void main(String[] args) throws Exception {
        if (SolumGameplayCore.available()) throw new AssertionError("unexpected_native_library");
        try {
            SolumGameplayCore.open("{}");
            throw new AssertionError("must_reject_without_library");
        } catch (IllegalStateException rejected) {
            if (!rejected.getMessage().contains("NO_JAVA_VM")) throw rejected;
        }
        java.lang.reflect.Method encoder = SolumGameplayCore.class.getDeclaredMethod("utf8", String.class);
        encoder.setAccessible(true);
        String unicode = "Строка \ud83d\ude42";
        byte[] encoded = (byte[]) encoder.invoke(null, unicode);
        if (!java.util.Arrays.equals(encoded, unicode.getBytes(java.nio.charset.StandardCharsets.UTF_8)))
            throw new AssertionError("UTF8_roundtrip");
        try {
            encoder.invoke(null, "\ud800");
            throw new AssertionError("unpaired_surrogate_must_reject");
        } catch (java.lang.reflect.InvocationTargetException rejected) {
            if (!(rejected.getCause() instanceof IllegalArgumentException)) throw rejected;
        }
        java.lang.reflect.Constructor<SolumGameplayCore.Result> constructor = SolumGameplayCore.Result.class
            .getDeclaredConstructor(boolean.class, boolean.class, String.class, long.class, String.class, byte[].class);
        constructor.setAccessible(true);
        SolumGameplayCore.Result dto = constructor.newInstance(true, false, "TEST", 1L, "DIAGNOSTIC", encoded);
        encoded[0] = '!';
        if (!unicode.equals(dto.outputJson())) throw new AssertionError("DTO_must_own_bytes_copy");
        System.out.println("CREATOR_JAVA_FAIL_CLOSED=PASS");
        System.out.println("CREATOR_JAVA_UTF8_AND_DTO_OWNERSHIP=PASS");
    }
}
