package com.solum.engine.coliseum;

import android.content.res.AssetManager;
import android.util.AtomicFile;

import com.solum.engine.runtime.locomotion.SolumTraversalObstacle;
import com.solum.engine.physics.SolumPhysicsDocumentOwner;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Base64;
import java.security.MessageDigest;

/**
 * Canonical bounded authoring owner for the Systems Coliseum vertical slice.
 *
 * <p>UI and Filament are adapters. Selection, room activation, transform validation,
 * transactions, persistence and collision truth live here so a touch gizmo, numeric inspector
 * and an agent command cannot silently create three different scene states.</p>
 */
public final class SolumColiseumController {
    public static final String OWNER = "SolumColiseumController";
    public static final String MANIFEST_ASSET = "env/p63/SOLUM_COLISEUM_MANIFEST_V1.json";
    public static final int SCHEMA_VERSION = 1;
    public static final int DOCUMENT_SCHEMA_VERSION = 3;
    public static final String DOCUMENT_SCHEMA = "solum.coliseum.document/v3";
    public static final String LEGACY_LAYOUT_SCHEMA = "solum.coliseum.layout/v1";
    private static final int MAX_HISTORY = 64;
    private static final int MAX_COMMAND_RECEIPTS = 128;
    private static final float MIN_SCALE = 0.025f;
    private static final float MAX_SCALE = 64.0f;

    public enum RoomState { UNLOADED, PREWARM, ACTIVE, SUSPENDED }
    public enum BodyMotion { STATIC, DYNAMIC, KINEMATIC }
    public enum CollisionRole { SOLID, TRIGGER, QUERY_ONLY, DISABLED }
    public enum TransformSpace { WORLD, LOCAL }
    public enum GizmoMode { MOVE, ROTATE, SCALE }
    public enum Axis { X, Y, Z, UNIFORM }
    public enum EditorMode { EDIT, SIMULATE, PLAY }

    public interface TransformSink {
        boolean apply(String fixtureId, int entity, Transform local, Transform world);
        void selectionChanged(Fixture fixture);
        default boolean visibilityChanged(Fixture fixture, boolean visible) { return true; }
    }

    public interface ActionSink {
        void roomStateChanged(String roomId, RoomState state);
        boolean trigger(Fixture fixture, String action);
        default void loopChanged(Fixture fixture, boolean enabled) { }
    }

    public static final class Transform {
        public final float x, y, z;
        public final float rotationX, rotationY, rotationZ;
        public final float scaleX, scaleY, scaleZ;

        public Transform(float x, float y, float z,
                float rotationX, float rotationY, float rotationZ,
                float scaleX, float scaleY, float scaleZ) {
            if (!finite(x, y, z, rotationX, rotationY, rotationZ,
                    scaleX, scaleY, scaleZ)
                    || scaleX < MIN_SCALE || scaleY < MIN_SCALE || scaleZ < MIN_SCALE
                    || scaleX > MAX_SCALE || scaleY > MAX_SCALE || scaleZ > MAX_SCALE) {
                throw new IllegalArgumentException("coliseum_transform_invalid");
            }
            this.x = x; this.y = y; this.z = z;
            this.rotationX = wrap(rotationX);
            this.rotationY = wrap(rotationY);
            this.rotationZ = wrap(rotationZ);
            this.scaleX = scaleX; this.scaleY = scaleY; this.scaleZ = scaleZ;
        }

        public Transform translated(float dx, float dy, float dz) {
            return new Transform(x + dx, y + dy, z + dz,
                rotationX, rotationY, rotationZ, scaleX, scaleY, scaleZ);
        }

        public Transform rotated(float dx, float dy, float dz) {
            return new Transform(x, y, z,
                rotationX + dx, rotationY + dy, rotationZ + dz,
                scaleX, scaleY, scaleZ);
        }

        public Transform scaled(float dx, float dy, float dz) {
            return new Transform(x, y, z, rotationX, rotationY, rotationZ,
                clamp(scaleX + dx, MIN_SCALE, MAX_SCALE),
                clamp(scaleY + dy, MIN_SCALE, MAX_SCALE),
                clamp(scaleZ + dz, MIN_SCALE, MAX_SCALE));
        }

        public JSONObject toJson() throws Exception {
            JSONObject out = new JSONObject();
            out.put("location", array(x, y, z));
            out.put("rotationDegrees", array(rotationX, rotationY, rotationZ));
            out.put("scale", array(scaleX, scaleY, scaleZ));
            return out;
        }

        public boolean sameBits(Transform other) {
            return other != null
                && Float.floatToIntBits(x) == Float.floatToIntBits(other.x)
                && Float.floatToIntBits(y) == Float.floatToIntBits(other.y)
                && Float.floatToIntBits(z) == Float.floatToIntBits(other.z)
                && Float.floatToIntBits(rotationX) == Float.floatToIntBits(other.rotationX)
                && Float.floatToIntBits(rotationY) == Float.floatToIntBits(other.rotationY)
                && Float.floatToIntBits(rotationZ) == Float.floatToIntBits(other.rotationZ)
                && Float.floatToIntBits(scaleX) == Float.floatToIntBits(other.scaleX)
                && Float.floatToIntBits(scaleY) == Float.floatToIntBits(other.scaleY)
                && Float.floatToIntBits(scaleZ) == Float.floatToIntBits(other.scaleZ);
        }
    }

    /** Immutable command shared by numeric, gizmo and future automation adapters. */
    public static final class TransformCommand {
        public final String requestId;
        public final String fixtureId;
        public final long expectedRevision;
        public final Transform transform;

        public TransformCommand(String requestId, String fixtureId,
                long expectedRevision, Transform transform) {
            this.requestId = requestId;
            this.fixtureId = fixtureId;
            this.expectedRevision = expectedRevision;
            this.transform = transform;
        }

        boolean samePayload(TransformCommand other) {
            return other != null
                && expectedRevision == other.expectedRevision
                && equal(requestId, other.requestId)
                && equal(fixtureId, other.fixtureId)
                && transform != null && transform.sameBits(other.transform);
        }
    }

    /** Downstream-observable outcome; UI must not infer success from its requested value. */
    public static final class TransformReceipt {
        public final String requestId;
        public final String fixtureId;
        public final boolean accepted;
        public final boolean duplicate;
        public final String reasonCode;
        public final long revisionBefore;
        public final long revisionAfter;
        public final Transform actualTransform;

        TransformReceipt(String requestId, String fixtureId, boolean accepted,
                boolean duplicate, String reasonCode, long revisionBefore,
                long revisionAfter, Transform actualTransform) {
            this.requestId = requestId == null ? "NONE" : requestId;
            this.fixtureId = fixtureId == null ? "NONE" : fixtureId;
            this.accepted = accepted;
            this.duplicate = duplicate;
            this.reasonCode = reasonCode;
            this.revisionBefore = revisionBefore;
            this.revisionAfter = revisionAfter;
            this.actualTransform = actualTransform;
        }

        TransformReceipt asDuplicate() {
            return new TransformReceipt(requestId, fixtureId, accepted, true,
                "IDEMPOTENT_REPLAY_OF_" + reasonCode, revisionBefore, revisionAfter,
                actualTransform);
        }

        JSONObject toJson() throws Exception {
            JSONObject out = new JSONObject();
            out.put("requestId", requestId);
            out.put("fixtureId", fixtureId);
            out.put("accepted", accepted);
            out.put("duplicate", duplicate);
            out.put("reasonCode", reasonCode);
            out.put("revisionBefore", revisionBefore);
            out.put("revisionAfter", revisionAfter);
            if (actualTransform != null) out.put("actualTransform", actualTransform.toJson());
            return out;
        }
    }

    private static final class CommandRecord {
        final TransformCommand command;
        final TransformReceipt receipt;
        CommandRecord(TransformCommand command, TransformReceipt receipt) {
            this.command = command;
            this.receipt = receipt;
        }
    }

    public static final class Module {
        public final String id;
        public final String family;
        public final float halfX, halfY, halfZ;

        Module(String id, String family, float halfX, float halfY, float halfZ) {
            this.id = requireId(id, "module");
            this.family = requireId(family, "module_family");
            if (!finite(halfX, halfY, halfZ) || halfX <= 0 || halfY <= 0 || halfZ <= 0) {
                throw new IllegalArgumentException("coliseum_module_bounds_invalid_" + id);
            }
            this.halfX = halfX; this.halfY = halfY; this.halfZ = halfZ;
        }
    }

    public static final class Room {
        public final String id;
        public final float minX, minY, minZ, maxX, maxY, maxZ;
        public final float focusEyeX, focusEyeY, focusEyeZ;
        public final float focusTargetX, focusTargetY, focusTargetZ;
        public final boolean implemented;
        private RoomState state;

        Room(String id, JSONArray bounds, JSONArray eye, JSONArray target,
                boolean implemented, RoomState initialState) throws Exception {
            this.id = requireId(id, "room");
            minX = number(bounds, 0); minY = number(bounds, 1); minZ = number(bounds, 2);
            maxX = number(bounds, 3); maxY = number(bounds, 4); maxZ = number(bounds, 5);
            if (!(maxX > minX && maxY > minY && maxZ > minZ)) {
                throw new IllegalArgumentException("coliseum_room_bounds_invalid_" + id);
            }
            focusEyeX = number(eye, 0); focusEyeY = number(eye, 1);
            focusEyeZ = number(eye, 2);
            focusTargetX = number(target, 0); focusTargetY = number(target, 1);
            focusTargetZ = number(target, 2);
            this.implemented = implemented;
            state = initialState;
        }

        public RoomState state() { return state; }
    }

    public static final class Fixture {
        public final String id;
        public final String nodeName;
        public final String roomId;
        public final Module module;
        public final String parentFixtureId;
        public final boolean editable;
        public final boolean autoLoop;
        public final BodyMotion bodyMotion;
        public final CollisionRole collisionRole;
        public final int collisionLayer;
        public final int collisionMask;
        public final String triggerAction;
        public final Transform authoredTransform;
        private Transform localTransform;
        private int entity;
        private boolean loopEnabled;
        private boolean locked;
        private boolean hidden;
        private String displayName;

        Fixture(String id, String nodeName, String roomId, Module module,
                String parentFixtureId, boolean editable, boolean autoLoop,
                BodyMotion bodyMotion, CollisionRole collisionRole,
                int collisionLayer, int collisionMask, String triggerAction,
                Transform transform) {
            this.id = requireId(id, "fixture");
            this.nodeName = requireId(nodeName, "node");
            this.roomId = requireId(roomId, "fixture_room");
            this.module = module;
            this.parentFixtureId = parentFixtureId == null ? "" : parentFixtureId;
            this.editable = editable;
            this.autoLoop = autoLoop;
            this.bodyMotion = bodyMotion;
            this.collisionRole = collisionRole;
            this.collisionLayer = collisionLayer;
            this.collisionMask = collisionMask;
            this.triggerAction = triggerAction == null ? "NONE" : triggerAction;
            authoredTransform = transform;
            localTransform = transform;
            loopEnabled = autoLoop;
            displayName = id;
        }

        public Transform localTransform() { return localTransform; }
        public int entity() { return entity; }
        public boolean loopEnabled() { return loopEnabled; }
        public boolean locked() { return locked; }
        public boolean hidden() { return hidden; }
        public String displayName() { return displayName; }
    }

    public static final class FocusTarget {
        public final float eyeX, eyeY, eyeZ, targetX, targetY, targetZ;
        FocusTarget(float eyeX, float eyeY, float eyeZ,
                float targetX, float targetY, float targetZ) {
            this.eyeX = eyeX; this.eyeY = eyeY; this.eyeZ = eyeZ;
            this.targetX = targetX; this.targetY = targetY; this.targetZ = targetZ;
        }
    }

    /** World bounds used by the canonical editor camera, independent of the old Meadow bounds. */
    public static final class NavigationBounds {
        public final float minX, minY, minZ, maxX, maxY, maxZ;

        NavigationBounds(float minX, float minY, float minZ,
                float maxX, float maxY, float maxZ) {
            this.minX = minX; this.minY = minY; this.minZ = minZ;
            this.maxX = maxX; this.maxY = maxY; this.maxZ = maxZ;
        }
    }

    public static final class Readback {
        public final String status;
        public final String selectedFixtureId;
        public final String activeRoomId;
        public final String mode;
        public final String editorMode;
        public final String space;
        public final String axis;
        public final float snap;
        public final int fixtureCount;
        public final int boundCount;
        public final int undoCount;
        public final int redoCount;
        public final long revision;
        public final long saveRevision;
        public final long documentRevision;
        public final long savedDocumentRevision;
        public final boolean dirty;
        public final String documentId;
        public final String documentStatus;

        Readback(SolumColiseumController owner) {
            status = owner.status;
            selectedFixtureId = owner.selectedFixtureId;
            activeRoomId = owner.activeRoomId;
            mode = owner.gizmoMode.name();
            editorMode = owner.editorMode.name();
            space = owner.transformSpace.name();
            axis = owner.axis.name();
            snap = owner.snap;
            fixtureCount = owner.fixtures.size();
            boundCount = owner.entityToFixture.size();
            undoCount = owner.undo.size();
            redoCount = owner.redo.size();
            revision = owner.revision;
            saveRevision = owner.saveRevision;
            documentRevision = owner.documentRevision;
            savedDocumentRevision = owner.savedDocumentRevision;
            dirty = documentRevision != savedDocumentRevision;
            documentId = owner.documentId;
            documentStatus = owner.documentStatus;
        }
    }

    private static final class EditCommand {
        final String fixtureId;
        final Transform before;
        final Transform after;
        EditCommand(String fixtureId, Transform before, Transform after) {
            this.fixtureId = fixtureId; this.before = before; this.after = after;
        }
    }

    private static final class FixtureDocumentState {
        final Transform transform;
        final boolean locked;
        final boolean hidden;
        final String displayName;

        FixtureDocumentState(Transform transform, boolean locked, boolean hidden,
                String displayName) {
            this.transform = transform;
            this.locked = locked;
            this.hidden = hidden;
            this.displayName = displayName;
        }
    }

    private static final class FixtureAutomationState {
        final Transform transform;
        final boolean loopEnabled;
        final boolean locked;
        final boolean hidden;
        final String displayName;

        FixtureAutomationState(Fixture fixture) {
            transform = fixture.localTransform;
            loopEnabled = fixture.loopEnabled;
            locked = fixture.locked;
            hidden = fixture.hidden;
            displayName = fixture.displayName;
        }
    }

    /**
     * Opaque bounded snapshot used only by the Node06 device-QA adapter. It keeps automation from
     * changing the live authoring document, history, selection or room state after the journey.
     */
    public static final class AutomationSandbox {
        private final SolumColiseumController owner;
        private final LinkedHashMap<String, FixtureAutomationState> fixtures;
        private final LinkedHashMap<String, RoomState> rooms;
        private final ArrayDeque<EditCommand> undo;
        private final ArrayDeque<EditCommand> redo;
        private final LinkedHashMap<String, CommandRecord> commandReceipts;
        private final String selectedFixtureId;
        private final String activeRoomId;
        private final TransformSpace transformSpace;
        private final GizmoMode gizmoMode;
        private final Axis axis;
        private final EditorMode editorMode;
        private final float snap;
        private final long localRequestSequence;
        private final TransformReceipt lastTransformReceipt;
        private final long revision;
        private final long saveRevision;
        private final long documentRevision;
        private final long savedDocumentRevision;
        private final String documentId;
        private final String documentStatus;
        private final String documentSaveDiagnostic;
        private final boolean physicsRestoreBlockedSave;
        private final String status;
        private final String fingerprint;

        private AutomationSandbox(SolumColiseumController source) {
            owner = source;
            fixtures = new LinkedHashMap<>();
            for (Fixture fixture : source.fixtures.values()) {
                fixtures.put(fixture.id, new FixtureAutomationState(fixture));
            }
            rooms = new LinkedHashMap<>();
            for (Room room : source.rooms.values()) rooms.put(room.id, room.state);
            undo = new ArrayDeque<>(source.undo);
            redo = new ArrayDeque<>(source.redo);
            commandReceipts = new LinkedHashMap<>(source.commandReceipts);
            selectedFixtureId = source.selectedFixtureId;
            activeRoomId = source.activeRoomId;
            transformSpace = source.transformSpace;
            gizmoMode = source.gizmoMode;
            axis = source.axis;
            editorMode = source.editorMode;
            snap = source.snap;
            localRequestSequence = source.localRequestSequence;
            lastTransformReceipt = source.lastTransformReceipt;
            revision = source.revision;
            saveRevision = source.saveRevision;
            documentRevision = source.documentRevision;
            savedDocumentRevision = source.savedDocumentRevision;
            documentId = source.documentId;
            documentStatus = source.documentStatus;
            documentSaveDiagnostic = source.lastDocumentSaveDiagnostic;
            physicsRestoreBlockedSave = source.physicsRestoreBlockedSave;
            status = source.status;
            fingerprint = source.automationFingerprint();
        }

        public String fingerprint() { return fingerprint; }
    }

    private final LinkedHashMap<String, Module> modules = new LinkedHashMap<>();
    private final LinkedHashMap<String, Room> rooms = new LinkedHashMap<>();
    private final LinkedHashMap<String, Fixture> fixtures = new LinkedHashMap<>();
    private final LinkedHashMap<Integer, String> entityToFixture = new LinkedHashMap<>();
    private final ArrayDeque<EditCommand> undo = new ArrayDeque<>();
    private final ArrayDeque<EditCommand> redo = new ArrayDeque<>();
    private final LinkedHashMap<String, CommandRecord> commandReceipts = new LinkedHashMap<>();
    private TransformSink transformSink;
    private ActionSink actionSink;
    private SolumPhysicsDocumentOwner physicsDocumentOwner;
    private boolean restoringPhysicsDocument;
    private boolean physicsRestoreBlockedSave;
    private static final int MAX_PHYSICS_BYTES = 256 * 1024;
    private static final int MAX_DOCUMENT_BYTES = 1024 * 1024;

    public void attachPhysicsDocumentOwner(SolumPhysicsDocumentOwner owner) {
        if (physicsDocumentOwner != null) physicsDocumentOwner.setAuthoringChangedListener(null);
        physicsDocumentOwner = owner;
        if (owner != null) owner.setAuthoringChangedListener(this::physicsAuthoringChanged);
    }
    public void physicsAuthoringChanged() {
        if (!restoringPhysicsDocument) { documentRevision++; revision++; }
    }
    private String selectedFixtureId = "NONE";
    private String activeRoomId = "LAB_HUB";
    private TransformSpace transformSpace = TransformSpace.WORLD;
    private GizmoMode gizmoMode = GizmoMode.MOVE;
    private Axis axis = Axis.X;
    private EditorMode editorMode = EditorMode.EDIT;
    private float snap = 0.25f;
    private Transform dragStart;
    private String dragFixtureId = "NONE";
    private String dragRequestId = "NONE";
    private long dragExpectedRevision = -1L;
    private long localRequestSequence;
    private TransformReceipt lastTransformReceipt = new TransformReceipt(
        "NONE", "NONE", false, false, "NO_COMMAND", 0L, 0L, null);
    private long revision;
    private long saveRevision;
    private long documentRevision;
    private long savedDocumentRevision;
    private String documentId = "SOLUM_COLISEUM_DEFAULT_LAYOUT";
    private String sourceAssetPath = "UNKNOWN";
    private String sourceAssetSha256 = "UNKNOWN";
    private String documentStatus = "UNSAVED_SOURCE_DEFAULT";
    private String status = "CREATED";

    public static SolumColiseumController load(AssetManager assets) throws Exception {
        if (assets == null) throw new IllegalArgumentException("coliseum_assets_missing");
        JSONObject root = new JSONObject(readAssetText(assets, MANIFEST_ASSET));
        if (!"solum.coliseum/v1".equals(root.optString("schema"))) {
            throw new IllegalArgumentException("coliseum_manifest_schema_invalid");
        }
        SolumColiseumController out = new SolumColiseumController();
        out.sourceAssetPath = root.optString("stageAsset", "UNKNOWN");
        out.sourceAssetSha256 = root.optString("stageSha256", "UNKNOWN");
        JSONArray moduleRows = root.getJSONArray("modules");
        for (int index = 0; index < moduleRows.length(); index++) {
            JSONObject row = moduleRows.getJSONObject(index);
            JSONArray half = row.getJSONArray("halfExtents");
            Module module = new Module(row.getString("id"), row.getString("family"),
                number(half, 0), number(half, 1), number(half, 2));
            if (out.modules.put(module.id, module) != null) {
                throw new IllegalArgumentException("coliseum_duplicate_module_" + module.id);
            }
        }
        JSONArray roomRows = root.getJSONArray("rooms");
        for (int index = 0; index < roomRows.length(); index++) {
            JSONObject row = roomRows.getJSONObject(index);
            RoomState initial = "LAB_HUB".equals(row.getString("id"))
                ? RoomState.ACTIVE : row.optBoolean("implemented", false)
                    ? RoomState.SUSPENDED : RoomState.UNLOADED;
            Room room = new Room(row.getString("id"), row.getJSONArray("bounds"),
                row.getJSONArray("focusEye"), row.getJSONArray("focusTarget"),
                row.optBoolean("implemented", false), initial);
            if (out.rooms.put(room.id, room) != null) {
                throw new IllegalArgumentException("coliseum_duplicate_room_" + room.id);
            }
        }
        JSONArray fixtureRows = root.getJSONArray("fixtures");
        for (int index = 0; index < fixtureRows.length(); index++) {
            JSONObject row = fixtureRows.getJSONObject(index);
            Module module = out.modules.get(row.getString("moduleId"));
            if (module == null) throw new IllegalArgumentException(
                "coliseum_fixture_module_missing_" + row.getString("id"));
            String roomId = row.getString("roomId");
            if (!out.rooms.containsKey(roomId)) throw new IllegalArgumentException(
                "coliseum_fixture_room_missing_" + row.getString("id"));
            Fixture fixture = new Fixture(row.getString("id"), row.getString("nodeName"),
                roomId, module, row.optString("parentFixtureId", ""),
                row.optBoolean("editable", false), row.optBoolean("autoLoop", false),
                BodyMotion.valueOf(row.optString("bodyMotion", "STATIC")),
                CollisionRole.valueOf(row.optString("collisionRole", "SOLID")),
                row.optInt("collisionLayer", 1), row.optInt("collisionMask", -1),
                row.optString("triggerAction", "NONE"), transform(row.getJSONObject("transform")));
            fixture.displayName = row.optString("displayName", fixture.id);
            if (out.fixtures.put(fixture.id, fixture) != null) {
                throw new IllegalArgumentException("coliseum_duplicate_fixture_" + fixture.id);
            }
        }
        for (Fixture fixture : out.fixtures.values()) {
            if (!fixture.parentFixtureId.isEmpty()
                    && !out.fixtures.containsKey(fixture.parentFixtureId)) {
                throw new IllegalArgumentException(
                    "coliseum_parent_fixture_missing_" + fixture.id);
            }
        }
        out.status = "MANIFEST_READY_MODULES_" + out.modules.size()
            + "_ROOMS_" + out.rooms.size() + "_FIXTURES_" + out.fixtures.size();
        return out;
    }

    public void attach(TransformSink transformSink, ActionSink actionSink) {
        if (transformSink == null) throw new IllegalArgumentException("coliseum_sink_missing");
        this.transformSink = transformSink;
        this.actionSink = actionSink;
        status = "ATTACHED_WAITING_ENTITY_BIND";
    }

    public boolean bindEntity(String fixtureId, int entity) {
        Fixture fixture = fixtures.get(fixtureId);
        if (fixture == null || entity == 0) return false;
        if (fixture.entity != 0) entityToFixture.remove(fixture.entity);
        fixture.entity = entity;
        entityToFixture.put(entity, fixture.id);
        boolean applied = apply(fixture)
            && (transformSink == null
                || transformSink.visibilityChanged(fixture, !fixture.hidden));
        status = applied ? "ENTITY_BOUND_" + fixture.id
            : "ENTITY_BIND_APPLY_FAILED_" + fixture.id;
        return applied;
    }

    public boolean selectEntity(int entity) {
        String fixtureId = entityToFixture.get(entity);
        return fixtureId != null && selectFixture(fixtureId);
    }

    public boolean selectFixture(String fixtureId) {
        Fixture fixture = fixtures.get(fixtureId);
        if (editorMode == EditorMode.PLAY) {
            status = "SELECTION_REJECTED_EDITOR_MODE_PLAY";
            return false;
        }
        if (fixture == null || !fixture.editable || fixture.entity == 0
                || fixture.hidden) {
            status = "SELECTION_REJECTED_UNKNOWN_OR_NOT_EDITABLE_" + fixtureId;
            return false;
        }
        if (dragStart != null && !fixture.id.equals(dragFixtureId) && !cancelDrag()) {
            status = "SELECTION_REJECTED_ACTIVE_PREVIEW_RESTORE_FAILED_" + fixtureId;
            return false;
        }
        selectedFixtureId = fixtureId;
        if (transformSink != null) transformSink.selectionChanged(fixture);
        status = "SELECTED_" + fixtureId;
        return true;
    }

    public void clearSelection() {
        if (dragStart != null && !cancelDrag()) {
            status = "SELECTION_CLEAR_REJECTED_ACTIVE_PREVIEW_RESTORE_FAILED";
            return;
        }
        selectedFixtureId = "NONE";
        if (transformSink != null) transformSink.selectionChanged(null);
        status = "SELECTION_CLEARED";
    }

    public Fixture selectedFixture() { return fixtures.get(selectedFixtureId); }
    public Fixture fixture(String id) { return fixtures.get(id); }
    public Room room(String id) { return rooms.get(id); }
    public List<Fixture> fixtures() {
        return Collections.unmodifiableList(new ArrayList<>(fixtures.values()));
    }
    public List<Room> rooms() {
        return Collections.unmodifiableList(new ArrayList<>(rooms.values()));
    }

    /**
     * Canonical mode boundary. Entering Play cannot inherit an editor preview or selection.
     * Runtime room/fixture actions remain separate from document mutation.
     */
    public boolean setEditorMode(EditorMode value) {
        if (value == null) {
            status = "EDITOR_MODE_REJECTED_NULL";
            return false;
        }
        if (value == editorMode) return true;
        if (dragStart != null && !cancelDrag()) {
            status = "EDITOR_MODE_REJECTED_ACTIVE_PREVIEW_RESTORE_FAILED_" + value;
            return false;
        }
        editorMode = value;
        revision++;
        if (value == EditorMode.PLAY) {
            selectedFixtureId = "NONE";
            if (transformSink != null) transformSink.selectionChanged(null);
        }
        status = "EDITOR_MODE_" + value;
        return true;
    }

    public void setGizmoMode(GizmoMode value) {
        if (value == null) return;
        if (!requireEditMode("GIZMO_MODE")) return;
        if (dragStart != null) {
            status = "GIZMO_MODE_REJECTED_ACTIVE_PREVIEW_" + dragFixtureId;
            return;
        }
        gizmoMode = value;
        refreshSelection();
    }

    public void setTransformSpace(TransformSpace value) {
        if (value == null) return;
        if (!requireEditMode("TRANSFORM_SPACE")) return;
        if (dragStart != null) {
            status = "TRANSFORM_SPACE_REJECTED_ACTIVE_PREVIEW_" + dragFixtureId;
            return;
        }
        transformSpace = value;
        refreshSelection();
    }

    public void setAxis(Axis value) {
        if (value == null) return;
        if (!requireEditMode("GIZMO_AXIS")) return;
        if (dragStart != null) {
            status = "GIZMO_AXIS_REJECTED_ACTIVE_PREVIEW_" + dragFixtureId;
            return;
        }
        axis = value;
        refreshSelection();
    }

    public void setSnap(float value) {
        if (!Float.isFinite(value) || value < 0.0f || value > 90.0f) {
            throw new IllegalArgumentException("coliseum_snap_invalid");
        }
        if (!requireEditMode("GIZMO_SNAP")) return;
        if (dragStart != null) {
            status = "GIZMO_SNAP_REJECTED_ACTIVE_PREVIEW_" + dragFixtureId;
            return;
        }
        snap = value;
    }

    public boolean beginDrag() {
        return beginDrag(nextLocalRequestId("gizmo"), revision);
    }

    public boolean beginDrag(String requestId, long expectedRevision) {
        if (!requireEditMode("DRAG_BEGIN")) return false;
        Fixture fixture = selectedFixture();
        if (fixture == null || !fixture.editable || fixture.locked || fixture.hidden) {
            status = "DRAG_BEGIN_REJECTED_TARGET_LOCKED_HIDDEN_OR_MISSING";
            return false;
        }
        if (dragStart != null) {
            status = "DRAG_BEGIN_REJECTED_ALREADY_ACTIVE_" + dragFixtureId;
            return false;
        }
        if (!validRequestId(requestId) || expectedRevision != revision) {
            status = !validRequestId(requestId) ? "DRAG_BEGIN_REJECTED_INVALID_REQUEST_ID"
                : "DRAG_BEGIN_REJECTED_STALE_REVISION";
            return false;
        }
        Transform parent = parentWorldTransform(fixture);
        if (gizmoMode == GizmoMode.ROTATE && parent != null && !uniformScale(parent)) {
            // Flattening a rotated child beneath anisotropic parent scale into this
            // TRS-only document would silently lose shear. Keep the source transform.
            status = "DRAG_BEGIN_REJECTED_PARENT_NONUNIFORM_SCALE_" + fixture.id;
            return false;
        }
        dragStart = fixture.localTransform;
        dragFixtureId = fixture.id;
        dragRequestId = requestId;
        dragExpectedRevision = expectedRevision;
        status = "DRAG_BEGIN_" + fixture.id;
        return true;
    }

    /** A single gesture updates preview state without creating unbounded undo entries. */
    public boolean drag(float primaryDelta) {
        if (editorMode != EditorMode.EDIT) return false;
        Fixture fixture = selectedFixture();
        if (fixture == null || dragStart == null || !fixture.id.equals(dragFixtureId)
                || !Float.isFinite(primaryDelta)) return false;
        float value = snap(primaryDelta, snapForMode());
        Transform candidate;
        if (gizmoMode == GizmoMode.MOVE) {
            float dx = axis == Axis.X ? value : 0.0f;
            float dy = axis == Axis.Y ? value : 0.0f;
            float dz = axis == Axis.Z ? value : 0.0f;
            if (transformSpace == TransformSpace.WORLD) {
                Transform parent = parentWorldTransform(fixture);
                if (parent != null) {
                    double yaw = Math.toRadians(parent.rotationY);
                    float localX = (float)(dx * Math.cos(yaw) - dz * Math.sin(yaw));
                    float localZ = (float)(dx * Math.sin(yaw) + dz * Math.cos(yaw));
                    dx = localX;
                    dz = localZ;
                }
            }
            candidate = dragStart.translated(dx, dy, dz);
        } else if (gizmoMode == GizmoMode.ROTATE) {
            float[] startLocal = rotation3(
                Math.toRadians(dragStart.rotationX),
                Math.toRadians(dragStart.rotationY),
                Math.toRadians(dragStart.rotationZ));
            float[] delta = rotation3(
                Math.toRadians(axis == Axis.X ? value : 0.0f),
                Math.toRadians(axis == Axis.Y || axis == Axis.UNIFORM ? value : 0.0f),
                Math.toRadians(axis == Axis.Z ? value : 0.0f));
            float[] resultLocal;
            if (transformSpace == TransformSpace.WORLD) {
                Transform parent = parentWorldTransform(fixture);
                if (parent == null) {
                    resultLocal = multiply3(delta, startLocal);
                } else {
                    float[] parentRotation = rotation3(
                        Math.toRadians(parent.rotationX),
                        Math.toRadians(parent.rotationY),
                        Math.toRadians(parent.rotationZ));
                    float[] startWorld = multiply3(parentRotation, startLocal);
                    resultLocal = multiply3(transpose3(parentRotation),
                        multiply3(delta, startWorld));
                }
            } else {
                resultLocal = multiply3(startLocal, delta);
            }
            candidate = withRotationMatrix(dragStart, resultLocal);
        } else {
            float dx = axis == Axis.X || axis == Axis.UNIFORM ? value : 0.0f;
            float dy = axis == Axis.Y || axis == Axis.UNIFORM ? value : 0.0f;
            float dz = axis == Axis.Z || axis == Axis.UNIFORM ? value : 0.0f;
            if (transformSpace == TransformSpace.WORLD) {
                Transform parent = parentWorldTransform(fixture);
                if (parent != null) {
                    dx /= parent.scaleX;
                    dy /= parent.scaleY;
                    dz /= parent.scaleZ;
                }
            }
            candidate = dragStart.scaled(dx, dy, dz);
        }
        return setTransformInternal(fixture, candidate, false);
    }

    public boolean commitDrag() {
        if (editorMode != EditorMode.EDIT) return false;
        Fixture fixture = selectedFixture();
        if (fixture == null || dragStart == null || !fixture.id.equals(dragFixtureId)) return false;
        TransformReceipt receipt = executeTransformCommand(new TransformCommand(
            dragRequestId, fixture.id, dragExpectedRevision, fixture.localTransform),
            dragStart, true);
        status = receipt.accepted ? "DRAG_COMMIT_" + fixture.id
            : "DRAG_COMMIT_REJECTED_" + receipt.reasonCode;
        return receipt.accepted;
    }

    public boolean hasActivePreview() { return dragStart != null; }

    public boolean cancelDrag() {
        Fixture fixture = fixtures.get(dragFixtureId);
        if (fixture == null || dragStart == null) {
            clearDragState();
            return false;
        }
        Transform restore = dragStart;
        boolean applied = setTransformInternal(fixture, restore, false);
        if (applied) {
            clearDragState();
        }
        status = applied ? "DRAG_CANCEL_RESTORED_" + fixture.id
            : "DRAG_CANCEL_RESTORE_FAILED_" + fixture.id;
        return applied;
    }

    public boolean setSelectedTransform(Transform transform) {
        Fixture fixture = selectedFixture();
        if (fixture == null || transform == null) return false;
        TransformReceipt receipt = applyTransformCommand(new TransformCommand(
            nextLocalRequestId("numeric"), fixture.id, revision, transform));
        return receipt.accepted;
    }

    public TransformReceipt applyTransformCommand(TransformCommand command) {
        return executeTransformCommand(command, null, false);
    }

    public TransformReceipt lastTransformReceipt() { return lastTransformReceipt; }

    public boolean resetSelectedTransform() {
        Fixture fixture = selectedFixture();
        return fixture != null && setSelectedTransform(fixture.authoredTransform);
    }

    public boolean undo() {
        if (!requireEditMode("UNDO")) return false;
        if (dragStart != null) {
            status = "UNDO_REJECTED_ACTIVE_PREVIEW_" + dragFixtureId;
            return false;
        }
        EditCommand command = undo.peekLast();
        if (command == null) { status = "UNDO_EMPTY"; return false; }
        Fixture fixture = fixtures.get(command.fixtureId);
        if (fixture == null || !setTransformInternal(fixture, command.before, true)) {
            status = "UNDO_APPLY_FAILED_" + command.fixtureId; return false;
        }
        undo.removeLast();
        redo.addLast(command);
        selectedFixtureId = fixture.id;
        refreshSelection();
        status = "UNDO_APPLIED_" + fixture.id;
        return true;
    }

    public boolean redo() {
        if (!requireEditMode("REDO")) return false;
        if (dragStart != null) {
            status = "REDO_REJECTED_ACTIVE_PREVIEW_" + dragFixtureId;
            return false;
        }
        EditCommand command = redo.peekLast();
        if (command == null) { status = "REDO_EMPTY"; return false; }
        Fixture fixture = fixtures.get(command.fixtureId);
        if (fixture == null || !setTransformInternal(fixture, command.after, true)) {
            status = "REDO_APPLY_FAILED_" + command.fixtureId; return false;
        }
        redo.removeLast();
        undo.addLast(command);
        selectedFixtureId = fixture.id;
        refreshSelection();
        status = "REDO_APPLIED_" + fixture.id;
        return true;
    }

    public boolean activateRoom(String roomId) {
        Room room = rooms.get(roomId);
        if (room == null || !room.implemented) {
            status = "ROOM_ACTIVATE_REJECTED_" + roomId; return false;
        }
        for (Room current : rooms.values()) {
            if (current.id.equals(roomId)) current.state = RoomState.ACTIVE;
            else if (current.implemented && current.state == RoomState.ACTIVE) {
                current.state = RoomState.SUSPENDED;
                notifyRoom(current);
            }
        }
        activeRoomId = roomId;
        notifyRoom(room);
        status = "ROOM_ACTIVE_" + roomId;
        revision++;
        return true;
    }

    public boolean prewarmRoom(String roomId) {
        Room room = rooms.get(roomId);
        if (room == null || !room.implemented) return false;
        if (room.state != RoomState.ACTIVE) room.state = RoomState.PREWARM;
        notifyRoom(room);
        status = "ROOM_PREWARM_" + roomId;
        return true;
    }

    public boolean deactivateRoom(String roomId) {
        Room room = rooms.get(roomId);
        if (room == null || "LAB_HUB".equals(roomId)) return false;
        room.state = room.implemented ? RoomState.SUSPENDED : RoomState.UNLOADED;
        notifyRoom(room);
        if (roomId.equals(activeRoomId)) activateRoom("LAB_HUB");
        status = "ROOM_SUSPENDED_" + roomId;
        return true;
    }

    public boolean resetRoom(String roomId) {
        if (!requireEditMode("ROOM_RESET")) return false;
        if (dragStart != null) {
            status = "ROOM_RESET_REJECTED_ACTIVE_PREVIEW_" + dragFixtureId;
            return false;
        }
        if (!rooms.containsKey(roomId)) {
            status = "ROOM_RESET_REJECTED_UNKNOWN_ROOM_" + roomId;
            return false;
        }
        boolean changed = false;
        for (Fixture fixture : fixtures.values()) {
            if (!fixture.roomId.equals(roomId) || !fixture.editable) continue;
            if (!fixture.localTransform.sameBits(fixture.authoredTransform)) {
                changed |= setTransformInternal(fixture, fixture.authoredTransform, true);
            }
        }
        undo.clear(); redo.clear();
        status = changed ? "ROOM_RESET_" + roomId : "ROOM_RESET_NO_EDITS_" + roomId;
        return true;
    }

    /** Lock is an authoring guard; selection/readback remain available. */
    public boolean setFixtureLocked(String fixtureId, boolean locked) {
        if (!requireEditMode("FIXTURE_LOCK")) return false;
        if (dragStart != null) {
            status = "FIXTURE_LOCK_REJECTED_ACTIVE_PREVIEW_" + dragFixtureId;
            return false;
        }
        Fixture fixture = fixtures.get(fixtureId);
        if (fixture == null || !fixture.editable) {
            status = "FIXTURE_LOCK_REJECTED_TARGET_" + fixtureId;
            return false;
        }
        if (fixture.locked != locked) {
            fixture.locked = locked;
            revision++;
            documentRevision++;
        }
        status = "FIXTURE_LOCK_" + fixtureId + "_" + (locked ? "ON" : "OFF");
        refreshSelection();
        return true;
    }

    /** Hidden state is executed by the renderer adapter, not inferred from selection UI. */
    public boolean setFixtureHidden(String fixtureId, boolean hidden) {
        if (!requireEditMode("FIXTURE_HIDE")) return false;
        if (dragStart != null) {
            status = "FIXTURE_HIDE_REJECTED_ACTIVE_PREVIEW_" + dragFixtureId;
            return false;
        }
        Fixture fixture = fixtures.get(fixtureId);
        if (fixture == null || fixture.entity == 0 || transformSink == null) {
            status = "FIXTURE_HIDE_REJECTED_TARGET_" + fixtureId;
            return false;
        }
        if (fixture.hidden == hidden) return true;
        if (!transformSink.visibilityChanged(fixture, !hidden)) {
            status = "FIXTURE_HIDE_REJECTED_DOWNSTREAM_" + fixtureId;
            return false;
        }
        fixture.hidden = hidden;
        revision++;
        documentRevision++;
        // Retain an already-selected hidden fixture so the current inspector can unhide it.
        // A later viewport pick cannot newly select hidden work.
        refreshSelection();
        status = "FIXTURE_HIDE_" + fixtureId + "_" + (hidden ? "ON" : "OFF");
        return true;
    }

    /** Display metadata is never used as identity; all commands keep stable FixtureID. */
    public boolean renameFixture(String fixtureId, String displayName) {
        if (!requireEditMode("FIXTURE_RENAME")) return false;
        if (dragStart != null) {
            status = "FIXTURE_RENAME_REJECTED_ACTIVE_PREVIEW_" + dragFixtureId;
            return false;
        }
        Fixture fixture = fixtures.get(fixtureId);
        String next = displayName == null ? "" : displayName.trim();
        if (fixture == null || next.isEmpty() || next.length() > 128) {
            status = "FIXTURE_RENAME_REJECTED_TARGET_OR_NAME_" + fixtureId;
            return false;
        }
        if (!next.equals(fixture.displayName)) {
            fixture.displayName = next;
            revision++;
            documentRevision++;
        }
        status = "FIXTURE_RENAMED_" + fixtureId;
        return true;
    }

    public FocusTarget focusRoom(String roomId) {
        Room room = rooms.get(roomId);
        if (room == null) return null;
        return new FocusTarget(room.focusEyeX, room.focusEyeY, room.focusEyeZ,
            room.focusTargetX, room.focusTargetY, room.focusTargetZ);
    }

    public FocusTarget focusFixture(String fixtureId) {
        Fixture fixture = fixtures.get(fixtureId);
        if (fixture == null) return null;
        Transform world = worldTransform(fixture);
        float radius = Math.max(fixture.module.halfX * world.scaleX,
            Math.max(fixture.module.halfY * world.scaleY,
                fixture.module.halfZ * world.scaleZ));
        float distance = clamp(radius * 5.0f, 4.0f, 22.0f);
        return new FocusTarget(world.x + distance * 0.60f,
            world.y + distance * 0.45f, world.z + distance,
            world.x, world.y, world.z);
    }

    public boolean triggerFixture(String fixtureId) {
        Fixture fixture = fixtures.get(fixtureId);
        if (fixture == null || "NONE".equals(fixture.triggerAction)) {
            status = "FIXTURE_TRIGGER_UNSUPPORTED_" + fixtureId; return false;
        }
        Room room = rooms.get(fixture.roomId);
        if (room == null || room.state != RoomState.ACTIVE) {
            status = "FIXTURE_TRIGGER_REJECTED_ROOM_NOT_ACTIVE_" + fixtureId; return false;
        }
        boolean accepted = actionSink != null
            && actionSink.trigger(fixture, fixture.triggerAction);
        status = accepted ? "FIXTURE_TRIGGERED_" + fixtureId
            : "FIXTURE_TRIGGER_REJECTED_BY_OWNER_" + fixtureId;
        return accepted;
    }

    /** Bounded lifecycle control shared by UI and future MCP/agent adapters. */
    public boolean setFixtureLoop(String fixtureId, boolean enabled) {
        Fixture fixture = fixtures.get(fixtureId);
        if (fixture == null || "NONE".equals(fixture.triggerAction)) {
            status = "FIXTURE_LOOP_UNSUPPORTED_" + fixtureId;
            return false;
        }
        fixture.loopEnabled = enabled;
        if (actionSink != null) actionSink.loopChanged(fixture, enabled);
        revision++;
        status = "FIXTURE_LOOP_" + fixtureId + "_" + (enabled ? "ON" : "OFF");
        return true;
    }

    public JSONObject fixtureStateJson(String fixtureId) throws Exception {
        Fixture fixture = fixtures.get(fixtureId);
        if (fixture == null) throw new IllegalArgumentException(
            "coliseum_fixture_missing_" + fixtureId);
        JSONObject out = new JSONObject();
        out.put("fixtureId", fixture.id);
        out.put("displayName", fixture.displayName);
        out.put("roomId", fixture.roomId);
        out.put("moduleId", fixture.module.id);
        out.put("moduleFamily", fixture.module.family);
        out.put("entity", fixture.entity);
        out.put("editable", fixture.editable);
        out.put("locked", fixture.locked);
        out.put("hidden", fixture.hidden);
        out.put("bodyMotion", fixture.bodyMotion.name());
        out.put("collisionRole", fixture.collisionRole.name());
        out.put("collisionLayer", fixture.collisionLayer);
        out.put("collisionMask", fixture.collisionMask);
        out.put("triggerAction", fixture.triggerAction);
        out.put("loopEnabled", fixture.loopEnabled);
        out.put("localTransform", fixture.localTransform.toJson());
        out.put("worldTransform", worldTransform(fixture).toJson());
        return out;
    }

    /** Immutable serialized source snapshot, not another scene store. Host calls stay
     * on this owner's serial thread. Only copies of payload bytes leave this object. */
    public static final class PreparedDocument {
        private final SolumColiseumController owner;
        private final SolumPhysicsDocumentOwner physicsOwner;
        private final byte[] payload;
        private final long serial;
        public final long ownerRevision, documentRevision;
        public final String documentId, sourceAssetPath, sourceAssetSha256, sha256;
        public final int editedFixtureCount;
        private PreparedDocument(SolumColiseumController owner, long serial,
                byte[] payload, int editedFixtureCount) throws Exception {
            this.owner = owner; this.serial = serial; this.payload = payload;
            this.physicsOwner = owner.physicsDocumentOwner;
            this.ownerRevision = owner.revision; this.documentRevision = owner.documentRevision;
            this.documentId = owner.documentId; this.sourceAssetPath = owner.sourceAssetPath;
            this.sourceAssetSha256 = owner.sourceAssetSha256;
            this.sha256 = physicsPayloadHash(payload); this.editedFixtureCount = editedFixtureCount;
        }
        public int sizeBytes() { return payload.length; }
        public byte[] copyBytes() { return payload.clone(); }
    }

    private long nextPreparedDocumentSerial;
    private long lastAcknowledgedDocumentSerial;
    private String lastDocumentSaveDiagnostic = "NONE";
    public String documentSaveDiagnostic() { return lastDocumentSaveDiagnostic; }

    private boolean rejectDocumentSave(String code, String actual) {
        documentStatus = code; status = "DOCUMENT_" + code;
        lastDocumentSaveDiagnostic = "OWNER=" + OWNER + " REASON_CODE=" + code
            + " INPUT_STATE=owner_revision:" + revision + ",document_revision:" + documentRevision
            + " EXPECTED=CURRENT_SNAPSHOT_AND_DURABLE_EXACT_BYTES"
            + " ACTUAL=" + (actual.length() > 128 ? actual.substring(0,128) : actual)
            + " ACTION_TAKEN=KEEP_SCENE_AND_LAST_GOOD_NO_ACK";
        return false;
    }

    /** Capture once; successful preparation does not clear dirty, history or saved revision. */
    public PreparedDocument prepareDocument() {
        if (physicsRestoreBlockedSave) {
            rejectDocumentSave("SAVE_REJECTED_UNRESTORED_PHYSICS_KEEP_LAST_GOOD", "PHYSICS_RESTORE_BLOCKED"); return null;
        }
        if (dragStart != null) {
            rejectDocumentSave("SAVE_REJECTED_ACTIVE_PREVIEW", "ACTIVE_DRAG");
            status = "LAYOUT_SAVE_REJECTED_ACTIVE_PREVIEW_" + dragFixtureId; return null;
        }
        final long beforeRevision = revision, beforeDocumentRevision = documentRevision;
        final SolumPhysicsDocumentOwner beforePhysics = physicsDocumentOwner;
        try {
            JSONObject root = new JSONObject();
            root.put("schema", DOCUMENT_SCHEMA);
            root.put("version", DOCUMENT_SCHEMA_VERSION);
            root.put("documentId", documentId);
            root.put("sourceAssetPath", sourceAssetPath);
            root.put("sourceAssetSha256", sourceAssetSha256);
            root.put("activeRoomId", activeRoomId);
            root.put("documentRevision", documentRevision);
            JSONArray edits = new JSONArray();
            for (Fixture fixture : fixtures.values()) {
                if (!fixture.editable || fixture.localTransform.sameBits(fixture.authoredTransform)
                        && !fixture.locked && !fixture.hidden
                        && fixture.id.equals(fixture.displayName)) {
                    continue;
                }
                JSONObject row = new JSONObject();
                row.put("fixtureId", fixture.id);
                row.put("displayName", fixture.displayName);
                row.put("locked", fixture.locked);
                row.put("hidden", fixture.hidden);
                row.put("transform", fixture.localTransform.toJson());
                edits.put(row);
            }
            root.put("editedTransforms", edits);
            if (physicsDocumentOwner != null) {
                byte[] physics = physicsDocumentOwner.captureAuthoring();
                if (physics == null || physics.length > MAX_PHYSICS_BYTES)
                    throw new IllegalArgumentException("PHYSICS_DOCUMENT_BYTE_BUDGET");
                JSONObject section = new JSONObject();
                section.put("schema", "solum.physics.authoring/v1");
                section.put("payload", Base64.getEncoder().encodeToString(physics));
                section.put("sha256", physicsPayloadHash(physics));
                root.put("physicsAuthoring", section);
            }
            byte[] documentBytes = (root.toString(2) + "\n").getBytes(StandardCharsets.UTF_8);
            if (documentBytes.length > MAX_DOCUMENT_BYTES)
                throw new IllegalArgumentException("DOCUMENT_BYTE_BUDGET");

            // Capture callbacks must not silently change the document while serializing.
            if (revision != beforeRevision || documentRevision != beforeDocumentRevision
                    || physicsDocumentOwner != beforePhysics) {
                rejectDocumentSave("SAVE_PREPARE_STALE", "OWNER_CHANGED_DURING_CAPTURE"); return null;
            }
            if (nextPreparedDocumentSerial == Long.MAX_VALUE)
                throw new IllegalStateException("SNAPSHOT_SERIAL_EXHAUSTED");
            return new PreparedDocument(this, ++nextPreparedDocumentSerial, documentBytes, edits.length());
        } catch (Throwable error) {
            rejectDocumentSave("SAVE_FAILED_LAST_KNOWN_GOOD_PRESERVED_" + error.getClass().getSimpleName(),
                "PREPARE_" + error.getClass().getSimpleName()); return null;
        }
    }

    private boolean acceptsPreparedDocument(PreparedDocument prepared) {
        if (prepared == null || prepared.owner != this)
            return rejectDocumentSave("SAVE_SNAPSHOT_OWNER_MISMATCH", "NULL_OR_FOREIGN_SNAPSHOT");
        if (physicsRestoreBlockedSave || dragStart != null)
            return rejectDocumentSave("SAVE_SNAPSHOT_STATE_BLOCKED", "PHYSICS_RESTORE_OR_DRAG");
        if (prepared.serial < lastAcknowledgedDocumentSerial)
            return rejectDocumentSave("SAVE_SNAPSHOT_SUPERSEDED", "OLDER_THAN_ACKNOWLEDGED");
        if (prepared.ownerRevision != revision || prepared.documentRevision != documentRevision
                || prepared.physicsOwner != physicsDocumentOwner
                || !prepared.documentId.equals(documentId)
                || !prepared.sourceAssetPath.equals(sourceAssetPath)
                || !prepared.sourceAssetSha256.equals(sourceAssetSha256))
            return rejectDocumentSave("SAVE_SNAPSHOT_STALE", "OWNER_OR_SOURCE_CHANGED");
        return true;
    }

    /** Atomic source-file write only; coordinator publishes manifest before acknowledgement.
     * File is a host capability, never an unchecked client path. No saved-state mutation. */
    public boolean writePreparedDocument(PreparedDocument prepared, File file) {
        if (!acceptsPreparedDocument(prepared)) return false;
        if (file == null) return rejectDocumentSave("SAVE_SNAPSHOT_PATH_MISSING", "NULL_FILE");
        try {
            AtomicFile atomic = new AtomicFile(file);
            FileOutputStream stream = atomic.startWrite();
            try { stream.write(prepared.payload); atomic.finishWrite(stream); }
            catch (Throwable error) { atomic.failWrite(stream); throw error; }
            documentStatus = "SNAPSHOT_WRITTEN_PENDING_ACK";
            status = "DOCUMENT_" + documentStatus;
            lastDocumentSaveDiagnostic = "OWNER=" + OWNER + " REASON_CODE=SAVE_SNAPSHOT_WRITTEN"
                + " INPUT_STATE=owner_revision:" + revision + ",document_revision:" + documentRevision
                + " EXPECTED=EXACT_SNAPSHOT_WRITE ACTUAL=WRITTEN_BYTES:" + prepared.payload.length
                + " ACTION_TAKEN=WAIT_PROJECT_COMMIT_NO_ACK";
            return true;
        } catch (Throwable error) {
            return rejectDocumentSave("SAVE_FAILED_LAST_KNOWN_GOOD_PRESERVED_" + error.getClass().getSimpleName(),
                "WRITE_" + error.getClass().getSimpleName());
        }
    }

    /** Acknowledge only after enclosing project commit; verify actual source file again.
     * Repeating the SAME snapshot acknowledgement is idempotent, without another saveRevision. */
    public boolean acknowledgePreparedDocument(PreparedDocument prepared, File file) {
        if (!acceptsPreparedDocument(prepared)) return false;
        if (file == null) return rejectDocumentSave("SAVE_SNAPSHOT_PATH_MISSING", "NULL_FILE");
        try {
            byte[] actual = readDocumentBounded(new AtomicFile(file));
            if (!java.util.Arrays.equals(prepared.payload, actual))
                return rejectDocumentSave("SAVE_SNAPSHOT_BYTES_MISMATCH", "FILE_NOT_PREPARED_BYTES");
            if (lastAcknowledgedDocumentSerial != prepared.serial) {
                saveRevision++; savedDocumentRevision = prepared.documentRevision;
                lastAcknowledgedDocumentSerial = prepared.serial;
            }
            documentStatus = "SAVED_ATOMIC_V3";
            status = "DOCUMENT_SAVED_EDITS_" + prepared.editedFixtureCount;
            lastDocumentSaveDiagnostic = "OWNER=" + OWNER + " REASON_CODE=SAVE_ACKNOWLEDGED"
                + " INPUT_STATE=owner_revision:" + revision + ",document_revision:" + documentRevision
                + " EXPECTED=DURABLE_EXACT_BYTES ACTUAL=VERIFIED_BYTES:" + actual.length
                + " ACTION_TAKEN=MARK_CAPTURED_DOCUMENT_SAVED";
            return true;
        } catch (Throwable error) {
            return rejectDocumentSave("SAVE_ACK_FAILED_" + error.getClass().getSimpleName(),
                "READ_" + error.getClass().getSimpleName());
        }
    }

    public boolean save(File file) {
        if (file == null) return false;
        PreparedDocument prepared = prepareDocument();
        return prepared != null && writePreparedDocument(prepared, file)
            && acknowledgePreparedDocument(prepared, file);
    }

    public boolean reload(File file) {
        if (!requireEditMode("LAYOUT_RELOAD")) return false;
        if (dragStart != null) {
            status = "LAYOUT_RELOAD_REJECTED_ACTIVE_PREVIEW_" + dragFixtureId;
            return false;
        }
        if (file == null || !file.isFile()
                && !new File(file.getPath() + ".bak").isFile()) {
            status = "LAYOUT_RELOAD_MISSING"; return false;
        }
        SolumPhysicsDocumentOwner.PreparedRestore physicsRestore = null;
        boolean physicsFinished = false;
        boolean physicsSectionAttempted = false;
        LinkedHashMap<Fixture, FixtureDocumentState> rollbackStates = null;
        LinkedHashMap<Room, RoomState> rollbackRooms = new LinkedHashMap<>();
        for (Room room : rooms.values()) rollbackRooms.put(room, room.state);
        String rollbackActiveRoom = activeRoomId;
        try {
            JSONObject root = new JSONObject(new String(
                readDocumentBounded(new AtomicFile(file)), StandardCharsets.UTF_8));
            String schema = root.optString("schema");
            boolean legacy = LEGACY_LAYOUT_SCHEMA.equals(schema)
                && root.optInt("version", -1) == SCHEMA_VERSION;
            boolean current = DOCUMENT_SCHEMA.equals(schema)
                && root.optInt("version", -1) == DOCUMENT_SCHEMA_VERSION;
            boolean previousV2 = "solum.coliseum.document/v2".equals(schema)
                && root.optInt("version", -1) == 2;
            if (!legacy && !current && !previousV2) {
                documentStatus = "RELOAD_SCHEMA_REJECTED";
                status = "DOCUMENT_" + documentStatus;
                return false;
            }
            if (!legacy && (!sourceAssetPath.equals(root.optString("sourceAssetPath"))
                    || !sourceAssetSha256.equals(root.optString("sourceAssetSha256")))) {
                documentStatus = "RELOAD_SOURCE_IDENTITY_MISMATCH";
                status = "DOCUMENT_" + documentStatus;
                return false;
            }
            LinkedHashMap<Fixture, FixtureDocumentState> targets = new LinkedHashMap<>();
            LinkedHashMap<Fixture, FixtureDocumentState> previous = new LinkedHashMap<>();
            for (Fixture fixture : fixtures.values()) {
                if (!fixture.editable) continue;
                targets.put(fixture, new FixtureDocumentState(
                    fixture.authoredTransform, false, false, fixture.id));
                previous.put(fixture, new FixtureDocumentState(
                    fixture.localTransform, fixture.locked, fixture.hidden,
                    fixture.displayName));
            }
            JSONArray edits = root.optJSONArray("editedTransforms");
            LinkedHashMap<String, Boolean> seen = new LinkedHashMap<>();
            if (edits != null) {
                for (int index = 0; index < edits.length(); index++) {
                    JSONObject row = edits.getJSONObject(index);
                    String fixtureId = row.getString("fixtureId");
                    Fixture fixture = fixtures.get(fixtureId);
                    if (fixture == null || !fixture.editable || seen.put(fixtureId, true) != null) {
                        throw new IllegalArgumentException(
                            fixture == null ? "document_fixture_missing_" + fixtureId
                                : "document_fixture_duplicate_" + fixtureId);
                    }
                    String displayName = legacy ? fixture.id
                        : row.optString("displayName", fixture.id).trim();
                    if (displayName.isEmpty() || displayName.length() > 128) {
                        throw new IllegalArgumentException(
                            "document_display_name_invalid_" + fixtureId);
                    }
                    targets.put(fixture, new FixtureDocumentState(
                        transform(row.getJSONObject("transform")),
                        !legacy && row.optBoolean("locked", false),
                        !legacy && row.optBoolean("hidden", false), displayName));
                }
            }
            String requestedRoom = root.optString("activeRoomId", "LAB_HUB");
            Room requested = rooms.get(requestedRoom);
            if (requested == null || !requested.implemented) {
                throw new IllegalArgumentException("document_room_invalid_" + requestedRoom);
            }
            if (root.has("physicsAuthoring")) {
                physicsSectionAttempted = true;
                if (!current || physicsDocumentOwner == null)
                    throw new IllegalStateException("PHYSICS_DOCUMENT_OWNER_REQUIRED");
                JSONObject section = root.getJSONObject("physicsAuthoring");
                String encoded = section.getString("payload");
                if (!"solum.physics.authoring/v1".equals(section.getString("schema"))
                        || encoded.length() > ((MAX_PHYSICS_BYTES + 2) / 3) * 4)
                    throw new IllegalArgumentException("PHYSICS_DOCUMENT_SCHEMA_OR_BUDGET");
                byte[] physics = Base64.getDecoder().decode(encoded);
                if (physics.length > MAX_PHYSICS_BYTES
                        || !physicsPayloadHash(physics).equals(section.getString("sha256")))
                    throw new IllegalArgumentException("PHYSICS_DOCUMENT_HASH_MISMATCH");
                restoringPhysicsDocument = true;
                physicsRestore = physicsDocumentOwner.prepareRestore(physics);
                if (physicsRestore == null) throw new IllegalStateException("PHYSICS_PREPARE_REQUIRED");
            }
            rollbackStates = previous;
            int applied = 0;
            for (Map.Entry<Fixture, FixtureDocumentState> row : targets.entrySet()) {
                Fixture fixture = row.getKey();
                FixtureDocumentState target = row.getValue();
                if (!setTransformInternal(fixture, target.transform, false, true)
                        || transformSink == null
                        || !transformSink.visibilityChanged(fixture, !target.hidden)) {
                    boolean restored = restoreDocumentState(previous);
                    documentStatus = restored
                        ? "RELOAD_REJECTED_DOWNSTREAM_ROLLED_BACK_" + fixture.id
                        : "RELOAD_REJECTED_DOWNSTREAM_ROLLBACK_FAILED_" + fixture.id;
                    status = "DOCUMENT_" + documentStatus;
                    return false;
                }
                fixture.locked = target.locked;
                fixture.hidden = target.hidden;
                fixture.displayName = target.displayName;
                applied++;
            }
            for (Room room : rooms.values()) {
                RoomState next = room.id.equals(requestedRoom) ? RoomState.ACTIVE
                    : room.implemented && room.state == RoomState.ACTIVE
                        ? RoomState.SUSPENDED : room.state;
                if (room.state != next) {
                    room.state = next;
                    notifyRoom(room);
                }
            }
            activeRoomId = requestedRoom;
            if (physicsRestore != null) physicsRestore.commit();
            refreshSelection();
            undo.clear(); redo.clear();
            saveRevision++;
            documentId = !legacy
                ? root.optString("documentId", documentId) : documentId;
            documentRevision = !legacy
                ? Math.max(0L, root.optLong("documentRevision", 0L)) : 0L;
            savedDocumentRevision = documentRevision;
            revision++;
            documentStatus = legacy ? "RELOADED_MIGRATED_V1_TO_V3_IN_MEMORY"
                : previousV2 ? "RELOADED_MIGRATED_V2_TO_V3_IN_MEMORY" : "RELOADED_VALIDATED_V3";
            status = "DOCUMENT_RELOADED_APPLIED_" + applied + "_" + documentStatus;
            if (physicsRestore != null) {
                try { physicsRestore.finish(); }
                catch (Throwable cleanupError) { documentStatus += "_PHYSICS_CLEANUP_PENDING"; }
            }
            physicsFinished = true;
            physicsRestoreBlockedSave = false;
            return true;
        } catch (Throwable error) {
            boolean restored = rollbackStates == null || restoreDocumentState(rollbackStates);
            for (Map.Entry<Room, RoomState> entry : rollbackRooms.entrySet()) {
                if (entry.getKey().state != entry.getValue()) {
                    entry.getKey().state = entry.getValue();
                    try { notifyRoom(entry.getKey()); } catch (Throwable ignored) { restored = false; }
                }
            }
            activeRoomId = rollbackActiveRoom;
            documentStatus = (restored ? "RELOAD_FAILED_NO_MUTATION_" : "RELOAD_ROLLBACK_INCOMPLETE_") + error.getClass().getSimpleName()
                + "_" + safeReason(error.getMessage());
            status = "DOCUMENT_" + documentStatus;
            return false;
        } finally {
            if (physicsSectionAttempted && !physicsFinished) physicsRestoreBlockedSave = true;
            if (!physicsFinished && physicsRestore != null) {
                try { physicsRestore.rollback(); }
                catch (Throwable rollbackError) {
                    documentStatus = "RELOAD_PHYSICS_ROLLBACK_FAILED_" + safeReason(rollbackError.getMessage());
                    status = "DOCUMENT_" + documentStatus;
                }
            }
            restoringPhysicsDocument = false;
        }
    }

    private static byte[] readDocumentBounded(AtomicFile file) throws Exception {
        try (InputStream in = file.openRead()) {
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] chunk = new byte[4096]; int count;
            while ((count = in.read(chunk)) != -1) {
                if (out.size() + count > MAX_DOCUMENT_BYTES)
                    throw new IllegalArgumentException("DOCUMENT_BYTE_BUDGET");
                out.write(chunk, 0, count);
            }
            return out.toByteArray();
        }
    }

    private static String physicsPayloadHash(byte[] bytes) throws Exception {
        byte[] digest = MessageDigest.getInstance("SHA-256").digest(bytes);
        StringBuilder hex = new StringBuilder(64);
        for (byte value : digest) hex.append(Character.forDigit((value >>> 4) & 15, 16))
            .append(Character.forDigit(value & 15, 16));
        return hex.toString();
    }

    public SolumTraversalObstacle[] collisionObstacles() {
        ArrayList<SolumTraversalObstacle> out = new ArrayList<>();
        for (Fixture fixture : fixtures.values()) {
            if (fixture.collisionRole != CollisionRole.SOLID) continue;
            Transform world = worldTransform(fixture);
            float hx = fixture.module.halfX * world.scaleX;
            float hy = fixture.module.halfY * world.scaleY;
            float hz = fixture.module.halfZ * world.scaleZ;
            // Current character resolver consumes AABBs. Rotated architecture is conservatively
            // enclosed; exact oriented Jolt shapes remain a later ULS/physics integration.
            double rx = Math.toRadians(world.rotationX);
            double ry = Math.toRadians(world.rotationY);
            double rz = Math.toRadians(world.rotationZ);
            float[] rotation = rotation3(rx, ry, rz);
            float ax = Math.abs(rotation[0]) * hx + Math.abs(rotation[3]) * hy
                + Math.abs(rotation[6]) * hz;
            float ay = Math.abs(rotation[1]) * hx + Math.abs(rotation[4]) * hy
                + Math.abs(rotation[7]) * hz;
            float az = Math.abs(rotation[2]) * hx + Math.abs(rotation[5]) * hy
                + Math.abs(rotation[8]) * hz;
            out.add(new SolumTraversalObstacle(fixture.id, "COLISEUM_SOLID", false,
                world.x - ax, world.y - ay, world.z - az,
                world.x + ax, world.y + ay, world.z + az));
        }
        return out.toArray(new SolumTraversalObstacle[0]);
    }

    public Transform worldTransform(Fixture fixture) {
        if (fixture == null || fixture.parentFixtureId.isEmpty()) {
            return fixture == null ? null : fixture.localTransform;
        }
        Fixture parent = fixtures.get(fixture.parentFixtureId);
        if (parent == null) return fixture.localTransform;
        Transform p = worldTransform(parent);
        Transform c = fixture.localTransform;
        float[] parentRotation = rotation3(
            Math.toRadians(p.rotationX), Math.toRadians(p.rotationY),
            Math.toRadians(p.rotationZ));
        float localX = c.x * p.scaleX;
        float localY = c.y * p.scaleY;
        float localZ = c.z * p.scaleZ;
        float rotatedX = parentRotation[0] * localX + parentRotation[3] * localY
            + parentRotation[6] * localZ;
        float rotatedY = parentRotation[1] * localX + parentRotation[4] * localY
            + parentRotation[7] * localZ;
        float rotatedZ = parentRotation[2] * localX + parentRotation[5] * localY
            + parentRotation[8] * localZ;
        float[] childRotation = rotation3(
            Math.toRadians(c.rotationX), Math.toRadians(c.rotationY),
            Math.toRadians(c.rotationZ));
        Transform rotation = withRotationMatrix(c, multiply3(parentRotation, childRotation));
        return new Transform(p.x + rotatedX, p.y + rotatedY, p.z + rotatedZ,
            rotation.rotationX, rotation.rotationY, rotation.rotationZ,
            p.scaleX * c.scaleX, p.scaleY * c.scaleY, p.scaleZ * c.scaleZ);
    }

    private Transform parentWorldTransform(Fixture fixture) {
        if (fixture == null || fixture.parentFixtureId.isEmpty()) return null;
        return worldTransform(fixtures.get(fixture.parentFixtureId));
    }

    public Readback readback() { return new Readback(this); }
    public String activeRoomId() { return activeRoomId; }
    public GizmoMode gizmoMode() { return gizmoMode; }
    public TransformSpace transformSpace() { return transformSpace; }
    public Axis axis() { return axis; }
    public float snap() { return snap; }
    public EditorMode editorMode() { return editorMode; }

    public NavigationBounds navigationBounds() {
        if (rooms.isEmpty()) return null;
        float minX = Float.POSITIVE_INFINITY, minY = Float.POSITIVE_INFINITY;
        float minZ = Float.POSITIVE_INFINITY, maxX = Float.NEGATIVE_INFINITY;
        float maxY = Float.NEGATIVE_INFINITY, maxZ = Float.NEGATIVE_INFINITY;
        for (Room room : rooms.values()) {
            minX = Math.min(minX, room.minX); minY = Math.min(minY, room.minY);
            minZ = Math.min(minZ, room.minZ); maxX = Math.max(maxX, room.maxX);
            maxY = Math.max(maxY, room.maxY); maxZ = Math.max(maxZ, room.maxZ);
        }
        return new NavigationBounds(minX, minY, minZ, maxX, maxY, maxZ);
    }

    public AutomationSandbox captureAutomationSandbox() {
        if (dragStart != null) {
            status = "AUTOMATION_SANDBOX_REJECTED_ACTIVE_PREVIEW_" + dragFixtureId;
            return null;
        }
        return new AutomationSandbox(this);
    }

    /** Restores the complete live editor truth captured before a bounded automation journey. */
    public boolean restoreAutomationSandbox(AutomationSandbox snapshot) {
        if (snapshot == null || snapshot.owner != this) {
            status = "AUTOMATION_SANDBOX_RESTORE_REJECTED_OWNER_MISMATCH";
            return false;
        }
        if (snapshot.fixtures.size() != fixtures.size()
                || snapshot.rooms.size() != rooms.size()) {
            status = "AUTOMATION_SANDBOX_RESTORE_REJECTED_TOPOLOGY_CHANGED";
            return false;
        }
        LinkedHashMap<Fixture, FixtureDocumentState> rollback = new LinkedHashMap<>();
        for (Fixture fixture : fixtures.values()) {
            if (!snapshot.fixtures.containsKey(fixture.id)) {
                status = "AUTOMATION_SANDBOX_RESTORE_REJECTED_FIXTURE_MISSING_" + fixture.id;
                return false;
            }
            rollback.put(fixture, new FixtureDocumentState(fixture.localTransform,
                fixture.locked, fixture.hidden, fixture.displayName));
        }
        clearDragState();
        for (Fixture fixture : fixtures.values()) {
            FixtureAutomationState target = snapshot.fixtures.get(fixture.id);
            boolean transformRestored = setTransformInternal(
                fixture, target.transform, false, true);
            boolean visibilityRestored = transformSink != null
                && transformSink.visibilityChanged(fixture, !target.hidden);
            if (!transformRestored || !visibilityRestored) {
                boolean rolledBack = restoreDocumentState(rollback);
                status = "AUTOMATION_SANDBOX_RESTORE_FAILED_" + fixture.id
                    + "_ROLLBACK_" + (rolledBack ? "PASS" : "FAIL");
                return false;
            }
        }
        for (Fixture fixture : fixtures.values()) {
            FixtureAutomationState target = snapshot.fixtures.get(fixture.id);
            if (fixture.loopEnabled != target.loopEnabled && actionSink != null) {
                actionSink.loopChanged(fixture, target.loopEnabled);
            }
            fixture.loopEnabled = target.loopEnabled;
            fixture.locked = target.locked;
            fixture.hidden = target.hidden;
            fixture.displayName = target.displayName;
        }
        for (Room room : rooms.values()) {
            RoomState target = snapshot.rooms.get(room.id);
            if (target == null) {
                status = "AUTOMATION_SANDBOX_RESTORE_REJECTED_ROOM_MISSING_" + room.id;
                return false;
            }
            if (room.state != target && actionSink != null) {
                actionSink.roomStateChanged(room.id, target);
            }
            room.state = target;
        }
        selectedFixtureId = snapshot.selectedFixtureId;
        activeRoomId = snapshot.activeRoomId;
        transformSpace = snapshot.transformSpace;
        gizmoMode = snapshot.gizmoMode;
        axis = snapshot.axis;
        editorMode = snapshot.editorMode;
        snap = snapshot.snap;
        localRequestSequence = snapshot.localRequestSequence;
        lastTransformReceipt = snapshot.lastTransformReceipt;
        undo.clear(); undo.addAll(snapshot.undo);
        redo.clear(); redo.addAll(snapshot.redo);
        commandReceipts.clear(); commandReceipts.putAll(snapshot.commandReceipts);
        revision = snapshot.revision;
        saveRevision = snapshot.saveRevision;
        documentRevision = snapshot.documentRevision;
        savedDocumentRevision = snapshot.savedDocumentRevision;
        documentId = snapshot.documentId;
        documentStatus = snapshot.documentStatus;
        lastDocumentSaveDiagnostic = snapshot.documentSaveDiagnostic;
        physicsRestoreBlockedSave = snapshot.physicsRestoreBlockedSave;
        status = snapshot.status;
        refreshSelection();
        return automationSandboxMatches(snapshot);
    }

    public boolean automationSandboxMatches(AutomationSandbox snapshot) {
        return snapshot != null && snapshot.owner == this
            && snapshot.fingerprint.equals(automationFingerprint());
    }

    public JSONObject snapshotJson() throws Exception {
        JSONObject out = new JSONObject();
        Readback readback = readback();
        out.put("owner", OWNER);
        out.put("status", readback.status);
        out.put("activeRoomId", readback.activeRoomId);
        out.put("selectedFixtureId", readback.selectedFixtureId);
        out.put("mode", readback.mode);
        out.put("editorMode", readback.editorMode);
        out.put("space", readback.space);
        out.put("axis", readback.axis);
        out.put("snap", readback.snap);
        out.put("fixtureCount", readback.fixtureCount);
        out.put("boundCount", readback.boundCount);
        out.put("undoCount", readback.undoCount);
        out.put("redoCount", readback.redoCount);
        out.put("revision", readback.revision);
        out.put("saveRevision", readback.saveRevision);
        out.put("documentRevision", readback.documentRevision);
        out.put("savedDocumentRevision", readback.savedDocumentRevision);
        out.put("dirty", readback.dirty);
        out.put("documentId", readback.documentId);
        out.put("documentStatus", readback.documentStatus);
        out.put("documentSaveDiagnostic", lastDocumentSaveDiagnostic);
        out.put("lastTransformReceipt", lastTransformReceipt.toJson());
        JSONArray states = new JSONArray();
        for (Room room : rooms.values()) {
            JSONObject row = new JSONObject();
            row.put("roomId", room.id);
            row.put("state", room.state.name());
            row.put("implemented", room.implemented);
            states.put(row);
        }
        out.put("rooms", states);
        return out;
    }

    private String automationFingerprint() {
        StringBuilder out = new StringBuilder(2048);
        out.append(selectedFixtureId).append('|').append(activeRoomId).append('|')
            .append(transformSpace).append('|').append(gizmoMode).append('|').append(axis)
            .append('|').append(editorMode).append('|').append(Float.floatToIntBits(snap))
            .append('|').append(localRequestSequence).append('|').append(revision)
            .append('|').append(saveRevision).append('|').append(documentRevision)
            .append('|').append(savedDocumentRevision).append('|').append(documentId)
            .append('|').append(documentStatus).append('|').append(status)
            .append('|').append(lastDocumentSaveDiagnostic);
        appendReceiptFingerprint(out, lastTransformReceipt);
        for (Room room : rooms.values()) {
            out.append("|R:").append(room.id).append(':').append(room.state);
        }
        for (Fixture fixture : fixtures.values()) {
            out.append("|F:").append(fixture.id).append(':').append(fixture.loopEnabled)
                .append(':').append(fixture.locked).append(':').append(fixture.hidden)
                .append(':').append(fixture.displayName);
            appendTransformFingerprint(out, fixture.localTransform);
        }
        for (EditCommand command : undo) appendEditFingerprint(out, "|U:", command);
        for (EditCommand command : redo) appendEditFingerprint(out, "|D:", command);
        for (Map.Entry<String, CommandRecord> row : commandReceipts.entrySet()) {
            CommandRecord record = row.getValue();
            out.append("|C:").append(row.getKey()).append(':')
                .append(record.command.fixtureId).append(':')
                .append(record.command.expectedRevision);
            appendTransformFingerprint(out, record.command.transform);
            appendReceiptFingerprint(out, record.receipt);
        }
        return out.toString();
    }

    private static void appendEditFingerprint(StringBuilder out, String prefix,
            EditCommand command) {
        out.append(prefix).append(command.fixtureId);
        appendTransformFingerprint(out, command.before);
        appendTransformFingerprint(out, command.after);
    }

    private static void appendReceiptFingerprint(StringBuilder out,
            TransformReceipt receipt) {
        out.append("|T:").append(receipt.requestId).append(':').append(receipt.fixtureId)
            .append(':').append(receipt.accepted).append(':').append(receipt.duplicate)
            .append(':').append(receipt.reasonCode).append(':')
            .append(receipt.revisionBefore).append(':').append(receipt.revisionAfter);
        appendTransformFingerprint(out, receipt.actualTransform);
    }

    private static void appendTransformFingerprint(StringBuilder out, Transform transform) {
        if (transform == null) { out.append(":NULL"); return; }
        out.append(':').append(Float.floatToIntBits(transform.x))
            .append(':').append(Float.floatToIntBits(transform.y))
            .append(':').append(Float.floatToIntBits(transform.z))
            .append(':').append(Float.floatToIntBits(transform.rotationX))
            .append(':').append(Float.floatToIntBits(transform.rotationY))
            .append(':').append(Float.floatToIntBits(transform.rotationZ))
            .append(':').append(Float.floatToIntBits(transform.scaleX))
            .append(':').append(Float.floatToIntBits(transform.scaleY))
            .append(':').append(Float.floatToIntBits(transform.scaleZ));
    }

    private TransformReceipt executeTransformCommand(TransformCommand command,
            Transform previewBefore, boolean previewAlreadyApplied) {
        long beforeRevision = revision;
        if (command == null || !validRequestId(command.requestId)
                || command.fixtureId == null || command.transform == null) {
            return publishReceipt(new TransformReceipt(
                command == null ? "NONE" : command.requestId,
                command == null ? "NONE" : command.fixtureId,
                false, false, "INVALID_COMMAND", beforeRevision, revision, null), null);
        }
        CommandRecord prior = commandReceipts.get(command.requestId);
        if (prior != null) {
            if (prior.command.samePayload(command)) {
                if (previewAlreadyApplied) clearDragState();
                return publishReceipt(prior.receipt.asDuplicate(), null);
            }
            if (previewAlreadyApplied) {
                Fixture previewFixture = fixtures.get(dragFixtureId);
                boolean restored = previewFixture != null && previewBefore != null
                    && setTransformInternal(previewFixture, previewBefore, false);
                if (restored) clearDragState();
                return publishReceipt(new TransformReceipt(command.requestId,
                    command.fixtureId, false, false, restored ? "REQUEST_ID_CONFLICT"
                        : "REQUEST_ID_CONFLICT_RESTORE_FAILED",
                    beforeRevision, revision, currentTransform(command.fixtureId)), null);
            }
            return publishReceipt(new TransformReceipt(command.requestId, command.fixtureId,
                false, false, "REQUEST_ID_CONFLICT", beforeRevision, revision,
                currentTransform(command.fixtureId)), null);
        }
        if (editorMode != EditorMode.EDIT) {
            TransformReceipt receipt = new TransformReceipt(command.requestId, command.fixtureId,
                false, false, "EDITOR_MODE_" + editorMode, beforeRevision, revision,
                currentTransform(command.fixtureId));
            return publishReceipt(receipt, new CommandRecord(command, receipt));
        }
        if (!previewAlreadyApplied && dragStart != null) {
            return publishReceipt(new TransformReceipt(command.requestId, command.fixtureId,
                false, false, "ACTIVE_PREVIEW", beforeRevision, revision,
                currentTransform(command.fixtureId)), null);
        }
        Fixture fixture = fixtures.get(command.fixtureId);
        if (fixture == null) {
            TransformReceipt receipt = new TransformReceipt(command.requestId, command.fixtureId,
                false, false, "TARGET_MISSING", beforeRevision, revision, null);
            return publishReceipt(receipt, new CommandRecord(command, receipt));
        }
        if (!fixture.editable || fixture.entity == 0 || fixture.locked || fixture.hidden) {
            TransformReceipt receipt = new TransformReceipt(command.requestId, command.fixtureId,
                false, false, !fixture.editable ? "TARGET_NOT_EDITABLE"
                    : fixture.entity == 0 ? "TARGET_UNBOUND"
                    : fixture.locked ? "TARGET_LOCKED" : "TARGET_HIDDEN",
                beforeRevision, revision, fixture.localTransform);
            return publishReceipt(receipt, new CommandRecord(command, receipt));
        }
        if (previewAlreadyApplied && (dragStart == null
                || !fixture.id.equals(dragFixtureId)
                || !command.requestId.equals(dragRequestId)
                || previewBefore == null
                || !fixture.localTransform.sameBits(command.transform))) {
            return publishReceipt(new TransformReceipt(command.requestId, command.fixtureId,
                false, false, "PREVIEW_STATE_MISMATCH", beforeRevision, revision,
                fixture.localTransform), null);
        }
        if (command.expectedRevision != revision) {
            boolean restored = !previewAlreadyApplied
                || setTransformInternal(fixture, previewBefore, false);
            if (previewAlreadyApplied && restored) clearDragState();
            String reason = restored ? "STALE_REVISION" : "STALE_REVISION_RESTORE_FAILED";
            TransformReceipt receipt = new TransformReceipt(command.requestId, command.fixtureId,
                false, false, reason, beforeRevision, revision, fixture.localTransform);
            return publishReceipt(receipt, restored ? new CommandRecord(command, receipt) : null);
        }
        Transform before = previewAlreadyApplied ? previewBefore : fixture.localTransform;
        if (before.sameBits(command.transform)) {
            if (previewAlreadyApplied) clearDragState();
            TransformReceipt receipt = new TransformReceipt(command.requestId, command.fixtureId,
                true, false, "NO_CHANGE", beforeRevision, revision, fixture.localTransform);
            return publishReceipt(receipt, new CommandRecord(command, receipt));
        }
        if (previewAlreadyApplied) {
            revision++;
            documentRevision++;
            refreshSelection();
            clearDragState();
        } else if (!setTransformInternal(fixture, command.transform, true)) {
            return publishReceipt(new TransformReceipt(command.requestId, command.fixtureId,
                false, false, "APPLY_FAILED", beforeRevision, revision,
                fixture.localTransform), null);
        }
        push(new EditCommand(fixture.id, before, command.transform));
        TransformReceipt receipt = new TransformReceipt(command.requestId, command.fixtureId,
            true, false, "APPLIED", beforeRevision, revision, fixture.localTransform);
        return publishReceipt(receipt, new CommandRecord(command, receipt));
    }

    private TransformReceipt publishReceipt(TransformReceipt receipt, CommandRecord record) {
        lastTransformReceipt = receipt;
        if (record != null) {
            commandReceipts.put(record.command.requestId, record);
            while (commandReceipts.size() > MAX_COMMAND_RECEIPTS) {
                commandReceipts.remove(commandReceipts.keySet().iterator().next());
            }
        }
        status = "TRANSFORM_COMMAND_" + receipt.reasonCode + "_" + receipt.fixtureId;
        return receipt;
    }

    private Transform currentTransform(String fixtureId) {
        Fixture fixture = fixtures.get(fixtureId);
        return fixture == null ? null : fixture.localTransform;
    }

    private String nextLocalRequestId(String source) {
        return source + "-" + (++localRequestSequence);
    }

    private static boolean validRequestId(String requestId) {
        if (requestId == null || requestId.isEmpty() || requestId.length() > 128) return false;
        for (int index = 0; index < requestId.length(); index++) {
            char value = requestId.charAt(index);
            if (!(value >= 'a' && value <= 'z') && !(value >= 'A' && value <= 'Z')
                    && !(value >= '0' && value <= '9') && value != '-' && value != '_'
                    && value != '.' && value != ':') return false;
        }
        return true;
    }

    private static boolean equal(String first, String second) {
        return first == null ? second == null : first.equals(second);
    }

    private void clearDragState() {
        dragStart = null;
        dragFixtureId = "NONE";
        dragRequestId = "NONE";
        dragExpectedRevision = -1L;
    }

    private boolean setTransformInternal(Fixture fixture, Transform transform, boolean bumpRevision) {
        return setTransformInternal(fixture, transform, bumpRevision, false);
    }

    private boolean setTransformInternal(Fixture fixture, Transform transform,
            boolean bumpRevision, boolean documentRestore) {
        // Internal owner-validated document/sandbox restoration includes read-only
        // fixtures too. Ordinary UI/agent transforms retain the editable gate.
        if (fixture == null || transform == null || !fixture.editable && !documentRestore
                || !documentRestore && (fixture.locked || fixture.hidden)
                || transformSink == null) {
            return false;
        }
        Transform before = fixture.localTransform;
        fixture.localTransform = transform;
        Transform world = worldTransform(fixture);
        if (!transformSink.apply(fixture.id, fixture.entity, transform, world)) {
            fixture.localTransform = before;
            return false;
        }
        if (bumpRevision) revision++;
        if (bumpRevision) documentRevision++;
        refreshSelection();
        return true;
    }

    private boolean apply(Fixture fixture) {
        return transformSink != null && transformSink.apply(
            fixture.id, fixture.entity, fixture.localTransform, worldTransform(fixture));
    }

    private void push(EditCommand command) {
        undo.addLast(command);
        while (undo.size() > MAX_HISTORY) undo.removeFirst();
        redo.clear();
    }

    private void refreshSelection() {
        if (transformSink != null) transformSink.selectionChanged(selectedFixture());
    }

    private boolean restoreDocumentState(
            LinkedHashMap<Fixture, FixtureDocumentState> previous) {
        boolean restored = true;
        for (Map.Entry<Fixture, FixtureDocumentState> row : previous.entrySet()) {
            Fixture fixture = row.getKey();
            FixtureDocumentState state = row.getValue();
            boolean transformRestored = setTransformInternal(
                fixture, state.transform, false, true);
            boolean visibilityRestored = transformSink != null
                && transformSink.visibilityChanged(fixture, !state.hidden);
            if (transformRestored && visibilityRestored) {
                fixture.locked = state.locked;
                fixture.hidden = state.hidden;
                fixture.displayName = state.displayName;
            } else {
                restored = false;
            }
        }
        refreshSelection();
        return restored;
    }

    private boolean requireEditMode(String operation) {
        if (editorMode == EditorMode.EDIT) return true;
        status = operation + "_REJECTED_EDITOR_MODE_" + editorMode;
        return false;
    }

    private static String safeReason(String value) {
        if (value == null || value.isEmpty()) return "UNKNOWN";
        StringBuilder out = new StringBuilder();
        for (int index = 0; index < value.length() && out.length() < 96; index++) {
            char c = value.charAt(index);
            out.append(Character.isLetterOrDigit(c) || c == '_' || c == '-'
                ? c : '_');
        }
        return out.toString();
    }

    private void notifyRoom(Room room) {
        if (actionSink != null) actionSink.roomStateChanged(room.id, room.state);
    }

    private float snapForMode() {
        if (snap <= 0.0f) return 0.0f;
        if (gizmoMode == GizmoMode.ROTATE) return Math.max(1.0f, snap * 60.0f);
        return gizmoMode == GizmoMode.SCALE ? Math.max(0.025f, snap * 0.25f) : snap;
    }

    private static float snap(float value, float step) {
        if (step <= 0.0f) return value;
        return Math.round(value / step) * step;
    }

    private static Transform transform(JSONObject row) throws Exception {
        JSONArray location = row.getJSONArray("location");
        JSONArray rotation = row.getJSONArray("rotationDegrees");
        JSONArray scale = row.getJSONArray("scale");
        return new Transform(number(location, 0), number(location, 1), number(location, 2),
            number(rotation, 0), number(rotation, 1), number(rotation, 2),
            number(scale, 0), number(scale, 1), number(scale, 2));
    }

    private static JSONArray array(float a, float b, float c) throws Exception {
        JSONArray out = new JSONArray(); out.put(a); out.put(b); out.put(c); return out;
    }

    private static float number(JSONArray array, int index) throws Exception {
        double value = array.getDouble(index);
        if (!Double.isFinite(value)) throw new IllegalArgumentException("coliseum_number_invalid");
        return (float)value;
    }

    private static String readAssetText(AssetManager assets, String path) throws Exception {
        try (InputStream input = assets.open(path, AssetManager.ACCESS_STREAMING);
                ByteArrayOutputStream output = new ByteArrayOutputStream()) {
            byte[] buffer = new byte[16 * 1024];
            int read; int total = 0;
            while ((read = input.read(buffer)) != -1) {
                total += read;
                if (total > 2 * 1024 * 1024) throw new IllegalArgumentException(
                    "coliseum_manifest_too_large");
                output.write(buffer, 0, read);
            }
            return output.toString("UTF-8");
        }
    }

    private static float[] rotation3(double x, double y, double z) {
        double cx = Math.cos(x), sx = Math.sin(x);
        double cy = Math.cos(y), sy = Math.sin(y);
        double cz = Math.cos(z), sz = Math.sin(z);
        // Column-major Rz * Ry * Rx, matching the existing Filament presenter
        // compose() order and Android Matrix.rotateM calls.
        return new float[] {
            (float)(cz * cy), (float)(sz * cy), (float)-sy,
            (float)(cz * sy * sx - sz * cx),
                (float)(sz * sy * sx + cz * cx), (float)(cy * sx),
            (float)(cz * sy * cx + sz * sx),
                (float)(sz * sy * cx - cz * sx), (float)(cy * cx)
        };
    }

    private static float[] multiply3(float[] left, float[] right) {
        float[] out = new float[9];
        for (int column = 0; column < 3; column++) {
            for (int row = 0; row < 3; row++) {
                out[column * 3 + row] =
                    left[row] * right[column * 3]
                    + left[3 + row] * right[column * 3 + 1]
                    + left[6 + row] * right[column * 3 + 2];
            }
        }
        return out;
    }

    private static float[] transpose3(float[] value) {
        return new float[] {
            value[0], value[3], value[6],
            value[1], value[4], value[7],
            value[2], value[5], value[8]
        };
    }

    private static Transform withRotationMatrix(Transform source, float[] rotation) {
        double sy = clamp(-rotation[2], -1.0f, 1.0f);
        double y = Math.asin(sy);
        double cy = Math.cos(y);
        double x;
        double z;
        if (Math.abs(cy) > 1.0e-6) {
            x = Math.atan2(rotation[5], rotation[8]);
            z = Math.atan2(rotation[1], rotation[0]);
        } else {
            // At gimbal lock many Euler triples represent the same matrix. Keep one
            // deterministic canonical decomposition; downstream truth is the matrix.
            x = Math.atan2(-rotation[7], rotation[4]);
            z = 0.0;
        }
        return new Transform(source.x, source.y, source.z,
            (float)Math.toDegrees(x), (float)Math.toDegrees(y), (float)Math.toDegrees(z),
            source.scaleX, source.scaleY, source.scaleZ);
    }

    private static String requireId(String value, String kind) {
        if (value == null || value.isEmpty() || !value.matches("[A-Z0-9_.-]+")) {
            throw new IllegalArgumentException("coliseum_" + kind + "_id_invalid");
        }
        return value;
    }

    private static boolean finite(float... values) {
        for (float value : values) if (!Float.isFinite(value)) return false;
        return true;
    }

    private static float wrap(float degrees) {
        float value = degrees % 360.0f;
        return value < -180.0f ? value + 360.0f : value > 180.0f ? value - 360.0f : value;
    }

    private static float clamp(float value, float min, float max) {
        return Math.max(min, Math.min(max, value));
    }

    private static boolean uniformScale(Transform value) {
        float largest = Math.max(1.0f,
            Math.max(Math.abs(value.scaleX),
                Math.max(Math.abs(value.scaleY), Math.abs(value.scaleZ))));
        float epsilon = largest * 1.0e-5f;
        return Math.abs(value.scaleX - value.scaleY) <= epsilon
            && Math.abs(value.scaleX - value.scaleZ) <= epsilon;
    }
}
