#include "SolumWorkUnitReceipt.h"
#include <cassert>

int main() {
    using namespace filament::workreceipt;
    int a=0,b=0;
    assert(read(&a)[0]==0);
    assert(set(&a,19));
    assert(!set(&b,19));
    begin(&a,1,70,1,1,100,200);
    identity(&a,100,true); identity(&a,200,false);
    commands(&a,true,0,1,0,20);
    commands(&a,false,1,0,30,0);
    presented(&a,70);
    auto r=read(&a);
    assert(r[1]==19 && r[3]==70 && r[4]==70);
    assert(r[9]==0 && r[10]==1 && r[13]==1 && r[14]==0);
    assert(r[15]==100 && r[16]==200 && r[17]==1);
    // Next frame must never retain previous FIELD counters or presentation.
    begin(&a,2,71,0,0,100,100);
    assert(read(&a)[10]==0 && read(&a)[4]==0);
    commands(&a,true,1,0,30,0); presented(&a,71);
    assert(read(&a)[9]==1 && read(&a)[10]==0);
    clear(&b); assert(tracked(&a)==19);
    clear(&a); assert(read(&a)[0]==0 && tracked(&a)==0);
    commands(&a,true,9,9,9,9); assert(read(&a)[0]==0);
    assert(set(&b,20)); clear(&b);
}
