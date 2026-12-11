#!/usr/bin/env python3
"""Persist three authored Anvil PBR recipes, bake via MCP and bind to Filament previews."""
import hashlib
import json

from check_anvil_architecture import ROOT, Design, call, need, pack, save, verify

OUT = ROOT/"_work/anvil_3d_20261121/materials_01"
DOC = "scene:22a00000-25a0-4a00-a110-000000000004"


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    shape = Design()
    floor = shape.rect(0,-.12,-1.2,7.4,.12,3.2)
    tiles = [shape.rect(x,.14,-.35,1.72,1.56,.49) for x in (-1.96,0,1.96)]
    for tile in tiles:
        tile["finish"]=dict(mode="round_caps",amount=.12,steps=6)
    empty=need(call("anvil.create",document_id=DOC,dry_run=False))["document"]
    doc=need(call("anvil.apply",document=empty,expected_revision=1,operations=shape.edits,dry_run=False))["document"]
    path=OUT/"material-tray.anvil.scene.json"
    save(path,doc)
    mesh=need(call("anvil.inspect",document=json.loads(path.read_bytes()),dry_run=False))["geometry"]
    solids=verify(mesh)
    common=dict(schema="solum.anvil.material",version=1,size=256)
    recipes = [
        dict(common,pattern="masonry",cells=6,seed=42,roughness=.78,metallic=0.,relief=.81,
             dark=[.062,.036,.023],light=[.46,.28,.162]),
        dict(common,pattern="brushed",cells=6,seed=87,roughness=.31,metallic=1.,relief=.24,
             dark=[.16,.065,.018],light=[.79,.45,.13]),
        dict(common,pattern="weave",cells=16,seed=348,roughness=.68,metallic=0.,relief=.46,
             dark=[.008,.043,.061],light=[.033,.23,.27])]
    materials={}
    evidence={}
    linear=("metallicRoughnessLinear","normalLinear")
    names=("baseColorSrgb",*linear)
    for tile,recipe in zip(tiles,recipes):
        name=recipe["pattern"]
        source=OUT/(name+".anvil.material.json")
        save(source,recipe)
        baked=need(call("anvil.material.bake",recipe=json.loads(source.read_bytes()),dry_run=False))["maps"]
        assert baked["size"]==recipe["size"] and baked["encoding"]=="RGB8_HEX"
        out=dict(source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),maps={})
        for channel in names:
            raw=bytes.fromhex(baked[channel])
            assert len(raw)==3*recipe["size"]**2 and len(set(raw))>4
            out["maps"][channel]=hashlib.sha256(raw).hexdigest()
        metal=bytes.fromhex(baked[linear[0]])
        assert set(metal[0::3])=={255} and set(metal[2::3])=={round(recipe["metallic"]*255)}
        evidence[name]=out
        materials[tile["id"]]=(name,baked)
    first=need(call("anvil.material.bake",recipe=recipes[0],dry_run=False))["maps"]
    assert first == materials[tiles[0]["id"]][1]
    alt=need(call("anvil.material.bake",recipe=dict(recipes[0],seed=99),dry_run=False))["maps"]
    assert alt["baseColorSrgb"]!= first["baseColorSrgb"]
    neutral=need(call("anvil.material.bake",recipe=dict(recipes[2],relief=0,size=64),dry_run=False))["maps"]
    normals=bytes.fromhex(neutral["normalLinear"])
    assert normals == bytes([128,128,255])*(64**2)
    reject=call("anvil.material.bake",recipe=dict(recipes[0],cells=5),dry_run=False)
    assert not reject["ok"] and reject["errors"]==["ANVIL_MATERIAL_GRID_BUDGET"]
    scene_tint={floor["id"]:(.12,.145,.17,0.,.85)}
    glb,n=pack(mesh,.12,(0,.82,.03),7.15,scene_tint,preview_maps=materials)
    (OUT/"swatches.glb").write_bytes(glb)
    receipt=dict(owner="ANVIL_MATERIAL_BAKE",stat="MCP_HOST_PASS",solids=solids,
        source_sha256=hashlib.sha256(path.read_bytes()).hexdigest(), recipes=evidence,
        deterministic=True, material_binding="GLTF_PBR_PREVIEW",
        derived=dict(swatches=dict(sha256=hashlib.sha256(glb).hexdigest(),triangles=n)))
    save(OUT/"receipt.json",receipt)
    print(json.dumps(receipt))


if __name__=="__main__":
    main()
