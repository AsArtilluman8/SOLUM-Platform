package com.solum.engine.vfx;

import java.io.File;
import java.nio.file.Files;
import org.json.*;

/** Cold presentation cues over already recorded states; NOT a particle runtime. */
final class SolumVfxPresentationSequence {
    final int frames;
    final float duration;
    final float[][] cues;
    SolumVfxPresentationSequence(String path,int sources) throws Exception {
        File file=new File(path);
        if(!file.isFile()||file.length()<1||file.length()>32768)throw new IllegalArgumentException("presentation_sequence_file_bound");
        JSONObject d=new JSONObject(new String(Files.readAllBytes(file.toPath()),"UTF-8"));
        if(!"solum.recorded-scene-presentation/v1".equals(d.getString("schema")))throw new IllegalArgumentException("presentation_sequence_schema");
        duration=(float)d.getDouble("duration");
        if(!Float.isFinite(duration)||duration<=0||duration>50)throw new IllegalArgumentException("presentation_sequence_duration");
        frames=Math.round(duration*60);
        JSONArray rows=d.getJSONArray("cues");
        if(rows.length()<1||rows.length()>80)throw new IllegalArgumentException("presentation_sequence_cue_bound");
        cues=new float[rows.length()][8];
        for(int i=0;i<cues.length;i++) {
            JSONArray row=rows.getJSONArray(i);
            if(row.length()!=8)throw new IllegalArgumentException("presentation_sequence_cue_layout");
            for(int j=0;j<8;j++){cues[i][j]=(float)row.getDouble(j);if(!Float.isFinite(cues[i][j]))throw new IllegalArgumentException("presentation_sequence_nonfinite");}
            float[] c=cues[i];
            if(c[0]<0||c[1]<=c[0]||c[1]>duration+.001||c[2]!=(int)c[2]||c[2]<0||c[2]>=sources||c[3]<0)throw new IllegalArgumentException("presentation_sequence_cue_range");
            if(i>0&&c[0]<cues[i-1][1]-.00001)throw new IllegalArgumentException("presentation_sequence_overlap");
        }
    }
    float[] cue(float time) {
        for(float[] c:cues)if(time>=c[0]&&time<c[1])return c;
        return null;
    }
    static int sourceFrame(SolumVfxRecordedSource source,float age) {
        int low=0,high=source.recordedFrameCount()-1;
        while(low<high){int middle=(low+high+1)/2;if(source.recordedTimeAt(middle)<=age+1e-6)low=middle;else high=middle-1;}
        return low;
    }
}
