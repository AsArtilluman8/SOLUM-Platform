/** Measures how often the host JVM Math functions differ from bionic libm (see diff_env_dump.py). */
public class LibmProbe { public static void main(String[] a) { java.util.Random r = new java.util.Random(5); StringBuilder s = new StringBuilder();
 for (int i = 0; i < 300000; i++) { double x = (r.nextDouble() * 2 - 1) * (i % 3 == 0 ? 1e-3 : i % 3 == 1 ? 7 : 1000); double y = r.nextDouble() * 2 - 1;
  s.append(Long.toHexString(Double.doubleToRawLongBits(x))).append(' ').append(Long.toHexString(Double.doubleToRawLongBits(y)));
  for (double v : new double[]{Math.sin(x), Math.cos(x), Math.tan(x), Math.atan2(y, x), Math.asin(y), Math.acos(y), Math.atan(x), Math.exp(y * 5), Math.log(Math.abs(x)), Math.pow(Math.abs(x), y * 3), Math.sqrt(Math.abs(x)), Math.cbrt(x), Math.hypot(x, y)})
   s.append(' ').append(Long.toHexString(Double.doubleToRawLongBits(v)));
  s.append('\n'); }
 System.out.print(s); } }
