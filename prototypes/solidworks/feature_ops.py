"""
Create geometry through the SolidWorks API: offset planes, sketches drawn in MODEL
coordinates (mm), extrudes and cuts. Use only on a test copy or a new part, after the
user approved the feature (other_changes in the edit policy).

Sketch points are given in the part's model coordinates and converted to sketch space
with the sketch's ModelToSketchTransform, so you never have to work out how a plane's
sketch axes map onto the model.

    b = Builder(mod, sw, model)
    b.offset_plane("Front Plane", 36.2, "Tray base plane")
    b.sketch("Tray base plane")
    b.polygon([(-29, 39, 36.2), (47, 39, 36.2), (47, 101, 36.2), (-29, 101, 36.2)])
    name = b.end_sketch("Tray plate sketch")
    b.extrude(name, 2.5, feature_name="Tray plate")

Every method raises if SolidWorks refuses, so a half-built model never passes silently.
"""

from __future__ import annotations

import pythoncom
from win32com.client import VARIANT

from sw_connect import typed

SW_REFPLANE_DISTANCE = 8          # swRefPlaneReferenceConstraint_Distance
SW_REFPLANE_FLIP = 256            # swRefPlaneReferenceConstraint_OptionFlip
END_BLIND, END_MIDPLANE = 0, 6    # swEndConditions_e


class Builder:
    def __init__(self, mod, sw, model):
        self.mod, self.sw, self.m = mod, sw, model
        self.fm = typed(mod, model.FeatureManager, "IFeatureManager")
        self.sk = typed(mod, model.SketchManager, "ISketchManager")
        self.ext = typed(mod, model.Extension, "IModelDocExtension")
        self.mu = typed(mod, sw.GetMathUtility(), "IMathUtility")
        self._xf = None

    # ---------------------------------------------------------------- selection
    def select(self, name: str, kind: str, append: bool = False) -> None:
        if not append:
            self.m.ClearSelection2(True)
        if not self.ext.SelectByID2(name, kind, 0, 0, 0, append, 0, None, 0):
            raise RuntimeError(f"Could not select {kind} '{name}'")

    def _last_feature(self):
        return typed(self.mod, self.m.FeatureByPositionReverse(0), "IFeature")

    # ---------------------------------------------------------------- planes
    def offset_plane(self, base: str, distance_mm: float, name: str, flip: bool = False):
        """Plane parallel to `base`, offset along its normal (flip=True for the other side)."""
        self.select(base, "PLANE")
        constraint = SW_REFPLANE_DISTANCE | (SW_REFPLANE_FLIP if flip else 0)
        f = self.fm.InsertRefPlane(constraint, abs(distance_mm) / 1000, 0, 0, 0, 0)
        if f is None:
            raise RuntimeError(f"InsertRefPlane failed for '{name}'")
        feat = self._last_feature()  # InsertRefPlane returns the IRefPlane, not the feature
        feat.Name = name
        return feat

    # ---------------------------------------------------------------- sketches
    def sketch(self, plane: str) -> None:
        self.select(plane, "PLANE")
        self.sk.InsertSketch(True)
        self.sk.AddToDB = True  # no snapping or inferred relations
        active = typed(self.mod, self.sk.ActiveSketch, "ISketch")
        self._xf = typed(self.mod, active.ModelToSketchTransform, "IMathTransform")

    def _p(self, x: float, y: float, z: float) -> tuple[float, float]:
        arr = VARIANT(pythoncom.VT_ARRAY | pythoncom.VT_R8, [x / 1000, y / 1000, z / 1000])
        pt = typed(self.mod, self.mu.CreatePoint(arr), "IMathPoint")
        q = typed(self.mod, pt.MultiplyTransform(self._xf), "IMathPoint").ArrayData
        if abs(q[2]) > 1e-6:
            raise ValueError(f"Point ({x}, {y}, {z}) mm is {q[2]*1000:.3f} mm off the sketch plane")
        return q[0], q[1]

    def polygon(self, pts_mm) -> None:
        """Closed polygon through model points (mm), which must lie on the sketch plane."""
        sp = [self._p(*p) for p in pts_mm]
        for a, b in zip(sp, sp[1:] + sp[:1]):
            if self.sk.CreateLine(a[0], a[1], 0, b[0], b[1], 0) is None:
                raise RuntimeError("CreateLine failed")

    def circle(self, centre_mm, radius_mm: float) -> None:
        cx, cy = self._p(*centre_mm)
        if self.sk.CreateCircleByRadius(cx, cy, 0, radius_mm / 1000) is None:
            raise RuntimeError("CreateCircleByRadius failed")

    def end_sketch(self, name: str) -> str:
        self.sk.AddToDB = False
        self.sk.InsertSketch(True)
        feat = self._last_feature()
        feat.Name = name
        self._xf = None
        return name

    # ---------------------------------------------------------------- features
    def extrude(self, sketch: str, depth_mm: float, feature_name: str,
                midplane: bool = False, reverse: bool = False):
        self.select(sketch, "SKETCH")
        f = self.fm.FeatureExtrusion3(
            True, False, reverse, END_MIDPLANE if midplane else END_BLIND, 0,
            depth_mm / 1000, 0, False, False, False, False, 0, 0,
            False, False, False, False, True, True, True, 0, 0, False)
        if f is None:
            raise RuntimeError(f"Extrude '{feature_name}' failed")
        feat = typed(self.mod, f, "IFeature")
        feat.Name = feature_name
        return feat

    def cut(self, sketch: str, depth_mm: float, feature_name: str, reverse: bool = False):
        self.select(sketch, "SKETCH")
        f = self.fm.FeatureCut4(
            True, False, reverse, END_BLIND, 0, depth_mm / 1000, 0,
            False, False, False, False, 0, 0, False, False, False, False,
            False, True, True, True, True, False, 0, 0, False, False)
        if f is None:
            raise RuntimeError(f"Cut '{feature_name}' failed")
        feat = typed(self.mod, f, "IFeature")
        feat.Name = feature_name
        return feat


def body_box_mm(mod, model):
    """Bounding box of the part's solid body, mm: (xmin, ymin, zmin, xmax, ymax, zmax)."""
    pd = mod.IPartDoc(model._oleobj_)
    bodies = pd.GetBodies2(0, True) or []
    if not bodies:
        return None
    return tuple(round(v * 1000, 2) for v in typed(mod, bodies[0], "IBody2").GetBodyBox())
