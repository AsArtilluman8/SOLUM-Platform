package com.solum.engine.vfx;

import com.solum.engine.runtime.authoring.SolumCurveAssetV1;
import static com.solum.engine.vfx.SolumVfxSystem.*;
import com.solum.engine.vfx.SolumVfxSystem.Module;

/**
 * Lossless native-authoring document, not the rounded presentation canonicalJson.
 * Ordered named fields make additions explicit schema changes. Floats use exact
 * hexadecimal text; strings escape backslash/tab/newline/CR. No reflective object
 * deserialization, executable code, implicit defaults, or preset reconstruction.
 * Source VM/LUT/recorded recipes remain in their existing import pipeline.
 */
public final class SolumVfxDocumentCodec {
    public static final String SCHEMA = "solum.vfx.authoring/v1";
    public static final String RGB_SCHEMA = "solum.vfx.authoring/v2";
    public static final String CONSTRUCTION_SCHEMA = "solum.vfx.authoring/v3";
    public static final String LEGACY_CONSTRUCTION_SOURCE_SCHEMA = "solum.vfx.authoring/v4";
    public static final String CONSTRUCTION_SOURCE_SCHEMA = "solum.vfx.authoring/v5";
    public static final String STAGE_SCHEMA = "solum.vfx.authoring/v6";
    public static final String STAGE_SOURCE_SCHEMA = "solum.vfx.authoring/v7";
    private static final int MAX_ITEMS = 1024;

    private SolumVfxDocumentCodec() {}

    public static String encode(SolumVfxRecipe recipe) {
        return encode(recipe,true);
    }
    private static String encode(SolumVfxRecipe recipe,boolean retainSource) {
        return encode(recipe,retainSource,false);
    }
    private static String encode(SolumVfxRecipe recipe,boolean retainSource,boolean legacySource) {
        if (recipe == null) throw invalid("RECIPE_MISSING");
        boolean rgb = false;
        if (recipe.system != null) for (Layer l : recipe.system.layers)
            if (l.material.features.emissionMode != EmissionRampMode.SCALAR) rgb = true;
        boolean source=retainSource && recipe.constructionProgram!=null && recipe.constructionProgram.hasSource();
        boolean stages=recipe.constructionProgram!=null&&recipe.constructionProgram.hasStageProgrammes();
        Transfer transfer = new Transfer(stages?(source?STAGE_SOURCE_SCHEMA:STAGE_SCHEMA):source?(legacySource?LEGACY_CONSTRUCTION_SOURCE_SCHEMA:CONSTRUCTION_SOURCE_SCHEMA):recipe.constructionProgram!=null?CONSTRUCTION_SCHEMA:rgb ? RGB_SCHEMA : SCHEMA, null);
        recipe(transfer, recipe);
        if(recipe.constructionProgram!=null)construction(transfer,recipe.constructionProgram,stages);
        if(source)transfer.s("construction.source.json",recipe.constructionProgram.sourceJson());
        return transfer.finish();
    }

    /** Hash of the existing canonical derived wire data, excluding only this
     * capsule and four kinds of revision counters. Runtime values, layer order,
     * resource identities and native geometry/phase bytes remain hash-bound.
     * History/document/compile revisions retain their independent stale guards. */
    public static String derivedRecipeSha256(SolumVfxRecipe recipe) {
        String wire=encode(recipe,false);StringBuilder data=new StringBuilder(wire.length());
        int start=0;
        while(start<wire.length()) {
            int end=wire.indexOf('\n',start);if(end<0)end=wire.length();
            int tab=wire.indexOf('\t',start);
            if(tab<0 || tab>=end || !wire.substring(start,tab).endsWith(".revision"))
                data.append(wire,start,end).append('\n');
            start=end+1;
        }
        return SolumVfxProjectResources.sha256(data.toString().getBytes(java.nio.charset.StandardCharsets.UTF_8));
    }

    /** Exact material state except immutable program identity/revision. Cold binding guard. */
    static String materialInstanceShape(SolumVfxSystem.MaterialDefinition definition) {
        Transfer transfer=new Transfer(SCHEMA,null);
        material(transfer,"material",definition);
        StringBuilder value=new StringBuilder();
        for(String line:transfer.finish().split("\n"))
            if(!line.startsWith("material.id\t") && !line.startsWith("material.revision\t"))
                value.append(line).append('\n');
        return SolumVfxProjectResources.sha256(value.toString().getBytes(java.nio.charset.StandardCharsets.UTF_8));
    }

    /** Parsing never publishes runtime/editor state; the existing compiler still admits it. */
    public static SolumVfxRecipe decode(String document) {
        if (document == null) throw invalid("MISSING");
        boolean legacySource=document.startsWith(LEGACY_CONSTRUCTION_SOURCE_SCHEMA+"\n");
        boolean stages=document.startsWith(STAGE_SCHEMA+"\n")||document.startsWith(STAGE_SOURCE_SCHEMA+"\n");
        boolean source=legacySource || document.startsWith(CONSTRUCTION_SOURCE_SCHEMA+"\n")||document.startsWith(STAGE_SOURCE_SCHEMA+"\n");
        boolean construction=stages || source || document.startsWith(CONSTRUCTION_SCHEMA+"\n");
        Transfer transfer = new Transfer(stages?(source?STAGE_SOURCE_SCHEMA:STAGE_SCHEMA):source?(legacySource?LEGACY_CONSTRUCTION_SOURCE_SCHEMA:CONSTRUCTION_SOURCE_SCHEMA):construction?CONSTRUCTION_SCHEMA:document.startsWith(RGB_SCHEMA+"\n") ? RGB_SCHEMA : SCHEMA, document);
        SolumVfxRecipe recipe = recipe(transfer, null);
        if(construction)recipe=recipe.withConstructionProgram(construction(transfer,null,stages));
        if(source) {
            String json=transfer.s("construction.source.json",null);
            recipe=recipe.withConstructionProgram(recipe.constructionProgram.withSource(
                json.getBytes(java.nio.charset.StandardCharsets.UTF_8),recipe));
        }
        transfer.finish();
        // Model constructors historically normalize IDs/ranges. Persistence must
        // reject such changes rather than quietly change a document on reopen.
        // Historical v4 omitted emissionMode. Its only recoverable default is
        // SCALAR, verified by the original derived v3 hash in withSource().
        // If that proof disagrees (including a lost RGB mode), reject; do not
        // guess. Re-encoding an admitted v4 document explicitly upgrades to v5.
        if (!encode(recipe,true,legacySource).equals(document)) throw invalid("NONCANONICAL_OR_NORMALIZED_INPUT");
        return recipe;
    }

    private static SolumVfxConstructionProgram construction(Transfer t,SolumVfxConstructionProgram p,boolean stages) {
        int count=t.count("construction.layers",p==null?0:p.size(),MAX_LAYERS);
        String[] ids=new String[count];double[][] phases=new double[count][];byte[][] geometry=new byte[count][];
        SolumVfxStageProgramme[] programmes=new SolumVfxStageProgramme[count];
        for(int i=0;i<count;i++) {
            String key="construction."+i;
            ids[i]=t.s(key+".layer",p==null?null:p.layerId(i));
            double[] phase=p==null?null:p.phase(i);
            int numbers=t.count(key+".phase",phase==null?0:phase.length,197);phases[i]=new double[numbers];
            for(int j=0;j<numbers;j++) {
                String number=t.s(key+".phase."+j,phase==null?null:Double.toHexString(phase[j]));
                try {phases[i][j]=Double.parseDouble(number);}
                catch(NumberFormatException error){throw invalid("CONSTRUCTION_NUMBER");}
            }
            String encoded=t.s(key+".geometry",p==null?null:p.geometryBase64(i));
            if(encoded.length()>((SolumVfxConstructionProgram.MAX_BYTES+2)/3)*4)
                throw invalid("CONSTRUCTION_BYTE_BUDGET");
            try {geometry[i]=java.util.Base64.getDecoder().decode(encoded);}
            catch(IllegalArgumentException error){throw invalid("CONSTRUCTION_BASE64");}
            if(stages) {
                SolumVfxStageProgramme stage=p==null?null:p.stageProgramme(i);
                String encodedStage=t.s(key+".stageProgramme",stage==null?"":stage.base64());
                if(encodedStage.length()>((SolumVfxStageProgramme.MAX_BYTES+2)/3)*4)throw invalid("STAGE_BYTE_BUDGET");
                if(!encodedStage.isEmpty()) {
                    try {programmes[i]=SolumVfxStageProgramme.decode(java.util.Base64.getDecoder().decode(encodedStage));}
                    catch(IllegalArgumentException error){throw invalid("STAGE_PACKET:"+error.getMessage());}
                }
            }
        }
        if(!t.reading)return p;
        SolumVfxConstructionProgram result=new SolumVfxConstructionProgram(ids,phases,geometry);
        for(int i=0;i<count;i++)if(programmes[i]!=null)result=result.withStageProgramme(ids[i],programmes[i]);
        return result;
    }

    private static SolumVfxRecipe recipe(Transfer t, SolumVfxRecipe r) {
        if (r != null && (r.sourceIdentity != null || r.recordedStateSha256 != null))
            throw invalid("SOURCE_RECIPE_PERSISTENCE_UNSUPPORTED");
        String id = t.s("recipe.id", r == null ? null : r.id);
        long revision = t.revision("recipe.revision", r == null ? 0 : r.revision);
        SolumVfxRecipe.Archetype archetype = t.e("recipe.archetype", SolumVfxRecipe.Archetype.class, r == null ? null : r.archetype);
        SolumVfxRecipe.Attachment attachment = t.e("recipe.attachment", SolumVfxRecipe.Attachment.class, r == null ? null : r.attachment);
        SolumVfxRecipe.SurfaceSemantic surface = t.e("recipe.surface", SolumVfxRecipe.SurfaceSemantic.class, r == null ? null : r.previewSurface);
        SolumVfxRecipe.ColorTheme theme = t.e("recipe.theme", SolumVfxRecipe.ColorTheme.class, r == null ? null : r.colorTheme);
        float pr=t.f("recipe.primaryR",r==null?0:r.primaryR), pg=t.f("recipe.primaryG",r==null?0:r.primaryG), pb=t.f("recipe.primaryB",r==null?0:r.primaryB);
        float ar=t.f("recipe.accentR",r==null?0:r.accentR), ag=t.f("recipe.accentG",r==null?0:r.accentG), ab=t.f("recipe.accentB",r==null?0:r.accentB);
        boolean sprite=t.b("recipe.sprite",r!=null&&r.sprite), ribbon=t.b("recipe.ribbon",r!=null&&r.ribbon);
        boolean mesh=t.b("recipe.mesh",r!=null&&r.mesh), light=t.b("recipe.light",r!=null&&r.light);
        float intensity=t.f("recipe.intensity",r==null?0:r.intensity), size=t.f("recipe.size",r==null?0:r.size);
        float speed=t.f("recipe.speed",r==null?0:r.speed), duration=t.f("recipe.durationSeconds",r==null?0:r.durationSeconds);
        float width=t.f("recipe.ribbonWidth",r==null?0:r.ribbonWidth);
        int sparks=t.i("recipe.sparkBudget",r==null?0:r.sparkBudget);
        float lightIntensity=t.f("recipe.lightIntensity",r==null?0:r.lightIntensity);
        SolumVfxSystem system=system(t,r==null?null:r.system);
        return t.reading ? new SolumVfxRecipe(id,revision,archetype,attachment,surface,theme,
            pr,pg,pb,ar,ag,ab,sprite,ribbon,mesh,light,intensity,size,speed,duration,width,sparks,
            lightIntensity,system,null,null) : r;
    }

    private static SolumVfxSystem system(Transfer t, SolumVfxSystem s) {
        t.require(s,"SYSTEM_MISSING");
        String id=t.s("system.id",s==null?null:s.id);
        long revision=t.revision("system.revision",s==null?0:s.revision);
        String capability=t.s("system.capability",s==null?null:s.capabilityId);
        String channel=t.s("system.eventChannel",s==null?null:s.eventChannelId);
        int count=t.count("system.layers",s==null?0:s.layers.length,MAX_LAYERS);
        Layer[] layers=t.reading?new Layer[count]:s.layers;
        for(int i=0;i<count;i++) {
            Layer layer=layer(t,"layer."+i,t.reading?null:layers[i]);
            if(t.reading) layers[i]=layer;
        }
        return t.reading?new SolumVfxSystem(id,revision,layers,capability,channel):s;
    }

    private static Layer layer(Transfer t,String p,Layer l) {
        t.require(l,"LAYER_MISSING");
        if(l!=null&&(l.birthProgram!=null||l.updateProgram!=null))
            throw invalid("SOURCE_PROGRAM_PERSISTENCE_UNSUPPORTED:"+p);
        String id=t.s(p+".id",l==null?null:l.id);
        long revision=t.revision(p+".revision",l==null?0:l.revision);
        boolean enabled=t.b(p+".enabled",l!=null&&l.enabled);
        Space space=t.e(p+".space",Space.class,l==null?null:l.space);
        SpawnShape shape=t.e(p+".shape",SpawnShape.class,l==null?null:l.spawnShape);
        RendererType renderer=t.e(p+".renderer",RendererType.class,l==null?null:l.renderer);
        SurfaceFilter surface=t.e(p+".surface",SurfaceFilter.class,l==null?null:l.surfaceFilter);
        int budget=t.i(p+".budget",l==null?0:l.budget);
        SolumVfxParameterSource lifetime=parameter(t,p+".lifetime",l==null?null:l.lifetime);
        SolumVfxParameterSource radius=parameter(t,p+".radius",l==null?null:l.spawnRadius);
        SolumVfxParameterSource size=parameter(t,p+".size",l==null?null:l.size);
        MaterialDefinition material=material(t,p+".material",l==null?null:l.material);
        String mesh=t.s(p+".mesh",l==null?null:l.meshResourceId), mask=t.s(p+".mask",l==null?null:l.maskResourceId);
        CoverageMode coverage=t.e(p+".coverage",CoverageMode.class,l==null?null:l.coverageMode);
        int count=t.count(p+".modules",l==null?0:l.modules.length,MAX_ITEMS);
        Module[] modules=t.reading?new Module[count]:l.modules;
        for(int i=0;i<count;i++) {
            Module module=module(t,p+".module."+i,t.reading?null:modules[i]);
            if(t.reading) modules[i]=module;
        }
        int eventsCount=t.count(p+".events",l==null?0:l.events.length,SolumVfxEventExecution.MAX_BINDINGS);
        EventBinding[] events=t.reading?new EventBinding[eventsCount]:l.events;
        for(int i=0;i<eventsCount;i++) {
            EventBinding event=event(t,p+".event."+i,t.reading?null:events[i]);
            if(t.reading) events[i]=event;
        }
        return t.reading?new Layer(id,revision,enabled,space,shape,renderer,surface,budget,
            lifetime,radius,size,material,modules,events,mesh,mask,coverage):l;
    }

    private static Module module(Transfer t,String p,Module m) {
        t.require(m,"MODULE_MISSING");
        String id=t.s(p+".id",m==null?null:m.id);
        Stage stage=t.e(p+".stage",Stage.class,m==null?null:m.stage);
        ModuleType type=t.e(p+".type",ModuleType.class,m==null?null:m.type);
        boolean enabled=t.b(p+".enabled",m!=null&&m.enabled);
        SolumVfxParameterSource x=parameter(t,p+".x",m==null?null:m.x), y=parameter(t,p+".y",m==null?null:m.y);
        SolumVfxParameterSource z=parameter(t,p+".z",m==null?null:m.z), value=parameter(t,p+".value",m==null?null:m.value);
        CollisionMode collision=t.e(p+".collision",CollisionMode.class,m==null?null:m.collisionMode);
        CollisionResponse response=t.e(p+".response",CollisionResponse.class,m==null?null:m.collisionResponse);
        return t.reading?new Module(id,stage,type,enabled,x,y,z,value,collision,response):m;
    }

    private static EventBinding event(Transfer t,String p,EventBinding e) {
        t.require(e,"EVENT_MISSING");
        String id=t.s(p+".id",e==null?null:e.id);
        EventTrigger trigger=t.e(p+".trigger",EventTrigger.class,e==null?null:e.trigger);
        EventActionType action=t.e(p+".action",EventActionType.class,e==null?null:e.action);
        String target=t.s(p+".target",e==null?null:e.targetId);
        SolumVfxParameterSource threshold=parameter(t,p+".threshold",e==null?null:e.threshold);
        SolumVfxWorldEffectRequest.Type world=t.e(p+".worldEffect",SolumVfxWorldEffectRequest.Type.class,e==null?null:e.worldEffectType);
        return t.reading?new EventBinding(id,trigger,action,target,threshold,world):e;
    }

    private static MaterialDefinition material(Transfer t,String p,MaterialDefinition m) {
        t.require(m,"MATERIAL_MISSING");
        String id=t.s(p+".id",m==null?null:m.id);
        long revision=t.revision(p+".revision",m==null?0:m.revision);
        SolumVfxColorSource color=color(t,p+".color",m==null?null:m.color);
        SolumVfxParameterSource emissive=parameter(t,p+".emissive",m==null?null:m.emissive);
        SolumVfxParameterSource opacity=parameter(t,p+".opacity",m==null?null:m.opacity);
        BlendMode blend=t.e(p+".blend",BlendMode.class,m==null?null:m.blendMode);
        DepthBehavior depth=t.e(p+".depth",DepthBehavior.class,m==null?null:m.depthBehavior);
        String texture=t.s(p+".texture",m==null?null:m.textureId);
        int columns=t.i(p+".columns",m==null?0:m.flipbookColumns), rows=t.i(p+".rows",m==null?0:m.flipbookRows);
        SolumVfxParameterSource scroll=parameter(t,p+".uvScroll",m==null?null:m.uvScroll);
        String dissolveMask=t.s(p+".dissolveMask",m==null?null:m.dissolveMaskId);
        boolean fresnel=t.b(p+".fresnel",m!=null&&m.fresnel), pbr=t.b(p+".meshPbr",m!=null&&m.meshPbrHook);
        boolean distortion=t.b(p+".distortion",m!=null&&m.distortionHook);
        boolean cast=t.b(p+".castShadows",m!=null&&m.castShadows), receive=t.b(p+".receiveShadows",m!=null&&m.receiveShadows);
        SolumVfxParameterSource dissolve=parameter(t,p+".dissolve",m==null?null:m.dissolve);
        SolumVfxParameterSource edge=parameter(t,p+".edgeSoftness",m==null?null:m.edgeSoftness);
        AtlasPlayback playback=t.e(p+".playback",AtlasPlayback.class,m==null?null:m.atlasPlayback);
        String erosion=t.s(p+".erosionMask",m==null?null:m.erosionMaskId);
        float su=t.f(p+".maskScaleU",m==null?0:m.maskScaleU), sv=t.f(p+".maskScaleV",m==null?0:m.maskScaleV);
        float du=t.f(p+".maskScrollU",m==null?0:m.maskScrollU), dv=t.f(p+".maskScrollV",m==null?0:m.maskScrollV);
        boolean invert=t.b(p+".maskInvert",m!=null&&m.maskInvert);
        LightingMode lighting=t.e(p+".lighting",LightingMode.class,m==null?null:m.lightingMode);
        float emission=t.f(p+".lightingEmission",m==null?0:m.lightingEmission);
        MaterialFeatureSet features=features(t,p+".features",m==null?null:m.features);
        return t.reading?new MaterialDefinition(id,revision,color,emissive,opacity,blend,depth,
            texture,columns,rows,scroll,dissolveMask,fresnel,pbr,distortion,cast,receive,dissolve,
            edge,playback,erosion,su,sv,du,dv,invert,lighting,emission,features):m;
    }

    private static MaterialFeatureSet features(Transfer t,String p,MaterialFeatureSet f) {
        t.require(f,"MATERIAL_FEATURES_MISSING");
        String opacity=t.s(p+".opacity",f==null?null:f.opacityId), emissive=t.s(p+".emissive",f==null?null:f.emissiveId);
        String remap=t.s(p+".alphaRemap",f==null?null:f.alphaRemapId), normal=t.s(p+".normal",f==null?null:f.normalId);
        String flow=t.s(p+".flow",f==null?null:f.flowId);
        float ow=t.f(p+".opacityStrength",f==null?0:f.opacityStrength), ew=t.f(p+".emissiveStrength",f==null?0:f.emissiveStrength);
        float aw=t.f(p+".alphaRemapStrength",f==null?0:f.alphaRemapStrength), nw=t.f(p+".normalStrength",f==null?0:f.normalStrength);
        float fw=t.f(p+".flowStrength",f==null?0:f.flowStrength), u=t.f(p+".flowSpeedU",f==null?0:f.flowSpeedU), v=t.f(p+".flowSpeedV",f==null?0:f.flowSpeedV);
        EmissionRampMode mode=t.rgb ? t.e(p+".emissionMode",EmissionRampMode.class,
            f==null?null:f.emissionMode) : EmissionRampMode.SCALAR;
        return t.reading?MaterialFeatureSet.of(opacity,emissive,remap,normal,flow,ow,ew,aw,nw,fw,u,v).withEmissionMode(mode):f;
    }

    private static SolumVfxParameterSource parameter(Transfer t,String p,SolumVfxParameterSource s) {
        t.require(s,"PARAMETER_MISSING");
        SolumVfxParameterSource.Kind kind=t.e(p+".kind",SolumVfxParameterSource.Kind.class,s==null?null:s.kind);
        if(kind==SolumVfxParameterSource.Kind.NATIVE_CURVE_LOOKUP) throw invalid("NATIVE_LUT_PERSISTENCE_UNSUPPORTED:"+p);
        SolumVfxParameterSource.Formula formula=t.e(p+".formula",SolumVfxParameterSource.Formula.class,s==null?null:s.formula);
        float a=t.f(p+".a",s==null?0:s.a), b=t.f(p+".b",s==null?0:s.b), c=t.f(p+".c",s==null?0:s.c), d=t.f(p+".d",s==null?0:s.d);
        String input=t.s(p+".input",s==null?null:s.inputId);
        String curve=t.s(p+".curve",s==null?null:s.documentCurve()==null?"":s.documentCurve().serialize());
        SolumCurveAssetV1 asset=t.reading&&!curve.isEmpty()?SolumCurveAssetV1.fromSerialized(curve):null;
        if(t.reading && !curve.isEmpty() && kind!=SolumVfxParameterSource.Kind.CURVE_OVER_LIFETIME)
            throw invalid("UNEXPECTED_CURVE:"+p);
        return t.reading?new SolumVfxParameterSource(kind,formula,a,b,c,d,input,asset):s;
    }

    private static SolumVfxColorSource color(Transfer t,String p,SolumVfxColorSource c) {
        t.require(c,"COLOR_MISSING");
        SolumVfxColorSource.Kind kind=t.e(p+".kind",SolumVfxColorSource.Kind.class,c==null?null:c.kind);
        String input=t.s(p+".input",c==null?null:c.inputId);
        float[] start=t.reading?new float[4]:c.documentStart(), end=t.reading?new float[4]:c.documentEnd();
        for(int i=0;i<4;i++) { start[i]=t.f(p+".start."+i,start[i]); end[i]=t.f(p+".end."+i,end[i]); }
        SolumCurveAssetV1[] curves=t.reading?null:c.documentChannels();
        int count=t.count(p+".curves",curves==null?0:curves.length,5);
        if((kind==SolumVfxColorSource.Kind.CHANNEL_CURVES_OVER_LIFETIME&&count!=5)
                ||(kind!=SolumVfxColorSource.Kind.CHANNEL_CURVES_OVER_LIFETIME&&count!=0))
            throw invalid("COLOR_CURVE_COUNT:"+p);
        if(t.reading && count>0) curves=new SolumCurveAssetV1[count];
        for(int i=0;i<count;i++) {
            String encoded=t.s(p+".curve."+i,t.reading?null:curves[i].serialize());
            if(t.reading) curves[i]=SolumCurveAssetV1.fromSerialized(encoded);
        }
        return t.reading?new SolumVfxColorSource(kind,start,end,input,curves):c;
    }

    private static IllegalArgumentException invalid(String reason) {
        return new IllegalArgumentException("VFX_DOCUMENT_"+reason);
    }

    /** One traversal drives both directions so field order cannot silently diverge. */
    static final class Transfer {
        final boolean reading;
        final boolean rgb;
        final String input;
        final StringBuilder output;
        int cursor;

        Transfer(String input) {
            this(SCHEMA, input);
        }

        /** Shared ordered authoring transport; schema remains owned by each codec. */
        Transfer(String schema, String input) {
            rgb=RGB_SCHEMA.equals(schema)||CONSTRUCTION_SCHEMA.equals(schema)||CONSTRUCTION_SOURCE_SCHEMA.equals(schema)
                ||STAGE_SCHEMA.equals(schema)||STAGE_SOURCE_SCHEMA.equals(schema);
            reading=input!=null;
            this.input=input;
            output=reading?null:new StringBuilder(8192);
            if(reading) {
                if(input.length()>SolumVfxDocumentFile.MAX_BYTES) throw invalid("TOO_LARGE");
                String header=schema+"\n";
                if(!input.startsWith(header)) throw invalid("SCHEMA_UNSUPPORTED");
                cursor=header.length();
            } else output.append(schema).append('\n');
        }

        void require(Object value,String reason) { if(!reading&&value==null) throw invalid(reason); }

        String s(String key,String value) {
            if(reading) {
                int end=input.indexOf('\n',cursor), tab=input.indexOf('\t',cursor);
                if(end<0||tab<cursor||tab>end||!input.substring(cursor,tab).equals(key))
                    throw invalid("FIELD_EXPECTED:"+key);
                String encoded=input.substring(tab+1,end);
                cursor=end+1;
                StringBuilder decoded=new StringBuilder(encoded.length());
                for(int i=0;i<encoded.length();i++) {
                    char c=encoded.charAt(i);
                    if(c=='\\') {
                        if(++i==encoded.length()) throw invalid("ESCAPE_INVALID:"+key);
                        char escaped=encoded.charAt(i);
                        if(escaped=='n') c='\n'; else if(escaped=='r') c='\r';
                        else if(escaped=='t') c='\t'; else if(escaped=='\\') c='\\';
                        else throw invalid("ESCAPE_INVALID:"+key);
                    } else if(c=='\t'||c=='\r'||c<32) throw invalid("STRING_CONTROL:"+key);
                    decoded.append(c);
                }
                return decoded.toString();
            }
            if(value==null) throw invalid("FIELD_MISSING:"+key);
            output.append(key).append('\t');
            for(int i=0;i<value.length();i++) {
                char c=value.charAt(i);
                if(c=='\\') output.append("\\\\"); else if(c=='\n') output.append("\\n");
                else if(c=='\r') output.append("\\r"); else if(c=='\t') output.append("\\t");
                else if(c<32) throw invalid("STRING_CONTROL:"+key); else output.append(c);
            }
            output.append('\n');
            if(output.length()>SolumVfxDocumentFile.MAX_BYTES) throw invalid("TOO_LARGE");
            return value;
        }

        float f(String key,float value) {
            String encoded=s(key,Float.toHexString(value));
            try { value=Float.parseFloat(encoded); }
            catch(NumberFormatException error) { throw invalid("FLOAT_INVALID:"+key); }
            if(!Float.isFinite(value)) throw invalid("FLOAT_NONFINITE:"+key);
            return value;
        }
        int i(String key,int value) {
            try { return Integer.parseInt(s(key,Integer.toString(value))); }
            catch(NumberFormatException error) { throw invalid("INTEGER_INVALID:"+key); }
        }
        long revision(String key,long value) {
            try { value=Long.parseLong(s(key,Long.toString(value))); }
            catch(NumberFormatException error) { throw invalid("REVISION_INVALID:"+key); }
            if(value<1) throw invalid("REVISION_INVALID:"+key);
            return value;
        }
        int count(String key,int value,int maximum) {
            value=i(key,value);
            if(value<0||value>maximum) throw invalid("COUNT_OUT_OF_RANGE:"+key);
            return value;
        }
        boolean b(String key,boolean value) {
            String encoded=s(key,Boolean.toString(value));
            if(!encoded.equals("true")&&!encoded.equals("false")) throw invalid("BOOLEAN_INVALID:"+key);
            return encoded.equals("true");
        }
        <E extends Enum<E>> E e(String key,Class<E> type,E value) {
            String encoded=s(key,value==null?null:value.name());
            try { return Enum.valueOf(type,encoded); }
            catch(IllegalArgumentException error) { throw invalid("ENUM_INVALID:"+key); }
        }
        String finish() {
            if(reading) { if(cursor!=input.length()) throw invalid("TRAILING_FIELDS"); return input; }
            return output.toString();
        }
    }
}
