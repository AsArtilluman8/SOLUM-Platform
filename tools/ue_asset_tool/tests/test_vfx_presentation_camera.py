from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[3]


class PresentationCameraTests(unittest.TestCase):
    def test_csv_pose_interpolation_and_invalid_basis(self):
        source='''package com.solum.engine.vfx;
public class PoseCheck { public static void main(String[] args){
float[][] k={{0,0,2,5,0,0,0,0,1,0,78},{1,0,1,2,0,0,0,0,1,0,78}};
SolumVfxPresentationCamera c=new SolumVfxPresentationCamera(k,true);float[] v=new float[10];
c.sample(.5f,v);if(v[1]!=1.5f||v[2]!=3.5f||v[9]!=78)throw new AssertionError("linear CSV pose");
k[0][1]=90;c.sample(0,v);if(v[0]!=0)throw new AssertionError("borrowed input");
try{new SolumVfxPresentationCamera(new float[][]{{0,0,0,1,0,0,0,0,0,1,78},{1,0,0,1,0,0,0,0,0,1,78}},true);throw new AssertionError("parallel up");}catch(IllegalArgumentException expected){}
}}'''
        with tempfile.TemporaryDirectory() as temporary:
            directory=Path(temporary);path=directory/'PoseCheck.java';path.write_text(source)
            result=subprocess.run(['javac','-J-Xmx128m','-d',str(directory),str(path),
                str(ROOT/'tools/device_reality_lab/probes/SolumVfxPresentationCamera.java')],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run(['java','-Xmx64m','-cp',str(directory),'com.solum.engine.vfx.PoseCheck'],capture_output=True,text=True,timeout=20)
            self.assertEqual(result.returncode,0,result.stderr)

    def test_key_interpolation_wrapped_yaw_copy_and_negative_cases(self):
        source='''package com.solum.engine.vfx;
public class CameraCheck {
static void near(float a,float b){if(Math.abs(a-b)>.0001f)throw new AssertionError(a+" != "+b);}
public static void main(String[] args){
float[][] k={{0,0,0,0,170,30,10,50},{2,2,4,6,-170,50,20,60}};
SolumVfxPresentationCamera camera=new SolumVfxPresentationCamera(k);k[0][6]=90;
float[] v=new float[7];camera.sample(0,v);near(v[5],10);
camera.sample(1,v);near(v[0],1);near(v[1],2);near(v[2],3);near(v[3],180);near(v[4],40);near(v[5],15);
camera.sample(7,v);near(v[5],20);near(v[6],60);
try{camera.sample(Float.NaN,v);throw new AssertionError("NaN");}catch(IllegalArgumentException expected){}
try{new SolumVfxPresentationCamera(new float[][]{{0,0,0,0,0,30,1,50},{0,0,0,0,0,30,1,50}});throw new AssertionError("order");}catch(IllegalArgumentException expected){}
try{new SolumVfxPresentationCamera(new float[][]{{0,0,0,0,0,90,1,50},{2,0,0,0,0,30,1,50}});throw new AssertionError("gimbal");}catch(IllegalArgumentException expected){}
}}'''
        with tempfile.TemporaryDirectory() as temporary:
            directory=Path(temporary);path=directory/'CameraCheck.java';path.write_text(source)
            result=subprocess.run(['javac','-J-Xmx128m','-d',str(directory),str(path),
                str(ROOT/'tools/device_reality_lab/probes/SolumVfxPresentationCamera.java')],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run(['java','-Xmx64m','-cp',str(directory),'com.solum.engine.vfx.CameraCheck'],capture_output=True,text=True,timeout=20)
            self.assertEqual(result.returncode,0,result.stderr)


if __name__=='__main__':unittest.main()
