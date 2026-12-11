package com.solum.engine.environment.p63;
import java.lang.reflect.*;
/** Prints the instance-field schema (declaration order, private included) of the environment classes:
 *  SCHEMA <Class[$Nested]> <field> <generic type>. Feeds tools/orrery/gen_env_visit.py. */
public final class EnvSchema {
    public static void main(String[] a) throws Exception {
        for (String n : a) {
            Class<?> c = Class.forName(n.contains(".") ? n : "com.solum.engine.environment.p63." + n);
            dump(c);
            for (Class<?> in : c.getDeclaredClasses()) if (!in.isEnum() && !in.isInterface()) dump(in);
        }
    }
    static void dump(Class<?> c) {
        for (Field f : c.getDeclaredFields()) {
            if (Modifier.isStatic(f.getModifiers()) || f.isSynthetic()) continue;
            System.out.println("SCHEMA " + c.getName().replaceAll(".*\\.", "") + " " + f.getName() + " " + f.getGenericType().getTypeName().replace(" ", ""));
        }
    }
}
