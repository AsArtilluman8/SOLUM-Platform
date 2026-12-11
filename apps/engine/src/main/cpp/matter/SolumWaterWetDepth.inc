// Shared C++/GLSL smooth positive part of mean depth. Width zero preserves
// SOURCE. Only the narrow shore band changes; this is not a flooding solver.
SOLUM_WET_INLINE SOLUM_WET_REAL solumWaterWetDepth(
        SOLUM_WET_REAL depth,SOLUM_WET_REAL width,SOLUM_WET_OUT slope) {
    if(width<=0.0||depth>=width){
        slope=depth>0.0?1.0:0.0;
        return depth>0.0?depth:0.0;
    }
    if(depth<=-width){
        slope=0.0;
        return 0.0;
    }
    SOLUM_WET_REAL span=depth+width;
    slope=span/(width+width);
    return (span*slope)*0.5;
}
