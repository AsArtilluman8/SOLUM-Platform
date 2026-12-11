package com.solum.engine.editor;

import java.util.Arrays;

/** Small code-native meshes shared by the existing Filament gizmo and host contracts.
 * Axis endpoints are +X=1; rings lie in YZ at radius1. Projection/hit truth is unchanged.
 * Built once at presenter creation, never per frame or during a drag. */
public final class SolumEditorGizmoGeometryV1 {
    public static final String DESIGN_ID = "SOLUM_TRANSFORM_HANDLES_V2";
    public static final float SHAFT_RADIUS = .012f;
    public static final float ARROW_RADIUS = .065f;
    public static final float RING_THICKNESS = .014f;

    public static final class Mesh {
        public final float[] positions;
        public final short[] indices;
        Mesh(float[] positions, short[] indices) {
            this.positions = positions;
            this.indices = indices;
        }
        public int vertexCount() { return positions.length / 3; }
    }

    private SolumEditorGizmoGeometryV1() { }

    public static Mesh moveArrow() {
        Builder b = new Builder();
        b.cylinder(.08f, .76f, SHAFT_RADIUS);
        b.cone(.76f, 1f, ARROW_RADIUS);
        return b.mesh();
    }

    public static Mesh scaleHandle() {
        Builder b = new Builder();
        b.cylinder(.08f, .89f, SHAFT_RADIUS);
        b.box(.945f, 0, 0, .055f, .055f, .055f);
        return b.mesh();
    }

    public static Mesh pivot() {
        Builder b = new Builder();
        b.box(0, 0, 0, .045f, .045f, .045f);
        return b.mesh();
    }

    public static Mesh rotationRing() {
        Builder b = new Builder();
        int segments = SolumEditorGizmoHitTest.ROTATION_RING_SEGMENTS;
        int sides = 6;
        for (int segment = 0; segment < segments; segment++) {
            double a = Math.PI * 2 * segment / segments;
            for (int side = 0; side < sides; side++) {
                double v = Math.PI * 2 * side / sides;
                float radius = 1f + RING_THICKNESS * (float)Math.cos(v);
                b.vertex(RING_THICKNESS * (float)Math.sin(v),
                    radius * (float)Math.cos(a), radius * (float)Math.sin(a));
            }
        }
        for (int segment = 0; segment < segments; segment++) {
            for (int side = 0; side < sides; side++) {
                int a = segment * sides + side;
                int c = ((segment + 1) % segments) * sides + side;
                int d = ((segment + 1) % segments) * sides + (side + 1) % sides;
                int e = segment * sides + (side + 1) % sides;
                b.triangle(a, c, d); b.triangle(a, d, e);
            }
        }
        return b.mesh();
    }

    /** Eight compact corner brackets, not a bright wire cage through the entire object. */
    public static Mesh selectionCorners() {
        Builder b = new Builder();
        for (int x : new int[] {-1, 1}) for (int y : new int[] {-1, 1}) {
            for (int z : new int[] {-1, 1}) {
                b.box(x*.84f, y, z, .16f, .006f, .006f);
                b.box(x, y*.84f, z, .006f, .16f, .006f);
                b.box(x, y, z*.84f, .006f, .006f, .16f);
            }
        }
        return b.mesh();
    }

    private static final class Builder {
        private float[] points = new float[768];
        private short[] indices = new short[1536];
        private int pointCount, indexCount;

        int vertex(float x, float y, float z) {
            if (pointCount + 3 > points.length) points = Arrays.copyOf(points, points.length*2);
            int vertex = pointCount / 3;
            if (vertex >= 65535) throw new IllegalStateException("gizmo_vertex_limit");
            points[pointCount++] = x; points[pointCount++] = y; points[pointCount++] = z;
            return vertex;
        }

        void triangle(int a, int b, int c) {
            if (indexCount + 3 > indices.length) indices = Arrays.copyOf(indices, indices.length*2);
            indices[indexCount++] = (short)a; indices[indexCount++] = (short)b;
            indices[indexCount++] = (short)c;
        }

        void box(float x, float y, float z, float hx, float hy, float hz) {
            int base = pointCount / 3;
            vertex(x-hx,y-hy,z-hz); vertex(x+hx,y-hy,z-hz);
            vertex(x+hx,y+hy,z-hz); vertex(x-hx,y+hy,z-hz);
            vertex(x-hx,y-hy,z+hz); vertex(x+hx,y-hy,z+hz);
            vertex(x+hx,y+hy,z+hz); vertex(x-hx,y+hy,z+hz);
            int[] faces = {0,2,1,0,3,2,4,5,6,4,6,7,0,1,5,0,5,4,
                3,7,6,3,6,2,0,4,7,0,7,3,1,2,6,1,6,5};
            for (int i = 0; i < faces.length; i += 3) {
                triangle(base+faces[i], base+faces[i+1], base+faces[i+2]);
            }
        }

        void cylinder(float start, float end, float radius) {
            int base = pointCount / 3;
            int sides = 12;
            for (int i = 0; i < sides; i++) {
                double a = Math.PI * 2 * i / sides;
                vertex(start, radius*(float)Math.cos(a), radius*(float)Math.sin(a));
                vertex(end, radius*(float)Math.cos(a), radius*(float)Math.sin(a));
            }
            int capA = vertex(start,0,0), capB = vertex(end,0,0);
            for (int i = 0; i < sides; i++) {
                int a = base+i*2, c = base+((i+1)%sides)*2;
                triangle(a,c,c+1); triangle(a,c+1,a+1);
                triangle(capA,c,a); triangle(capB,a+1,c+1);
            }
        }

        void cone(float start, float end, float radius) {
            int base = pointCount / 3;
            int sides = 12;
            for (int i = 0; i < sides; i++) {
                double a = Math.PI * 2 * i / sides;
                vertex(start, radius*(float)Math.cos(a), radius*(float)Math.sin(a));
            }
            int tip = vertex(end,0,0), cap = vertex(start,0,0);
            for (int i = 0; i < sides; i++) {
                int a = base+i, c = base+(i+1)%sides;
                triangle(a,c,tip); triangle(cap,c,a);
            }
        }

        Mesh mesh() {
            return new Mesh(Arrays.copyOf(points, pointCount), Arrays.copyOf(indices, indexCount));
        }
    }
}
