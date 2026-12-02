"""
Catalog preparation automation for CATIA V5 parts.

Steps driven by the Part > Catalog preparation page:
  2. create_parameters   - 6 params ({name}_Trans_X/Y/Z, {name}_Rot_X/Y/Z)
  3. add_geometric_set   - {name}_GeoSet
  4. add_point           - {name}_Point inside the GeoSet
  5. add_point_formulas  - bind point x/y/z to {name}_Trans_X/Y/Z
  6. add_axis_system     - {name}_Axissystem, Standard (Absolut), origin = {name}_Point
  7. add_turns           - 3 rotations per selected body ({name}_Rot_X/Y/Z)
  8. add_axis_to_axis    - axis-to-axis transformation per selected body
"""

from pycatia.knowledge_interfaces.length import Length
from pycatia.exception_handling.exceptions import CATIAApplicationException

from application.pycatia_scripts.common import get_output
from application.support.documents import get_part_document

import tempfile
from pathlib import Path

MACRO_DIR = Path(__file__).resolve().parents[2] / 'static' / 'macros'


def _ctx():
    """Return (pt_part_document, part, output) or (None, None, output_with_errors)."""
    output = get_output()
    pt_doc, errors = get_part_document()
    output['errors'] += errors
    if output['errors']:
        return None, None, output
    return pt_doc, pt_doc.part, output


def _get_geoset_and_point(part, name):
    """Return (geoset, point) or (None, None) — caller checks output errors."""
    try:
        gs = part.hybrid_bodies.item(f'{name}_GeoSet')
    except CATIAApplicationException:
        return None, None
    try:
        point = gs.hybrid_shapes.item(f'{name}_Point')
    except CATIAApplicationException:
        return gs, None
    return gs, point


# --- Section 2: Create Parameters ---
def create_parameters(name):
    pt_doc, part, output = _ctx()
    if output['errors']:
        return output

    params = part.parameters

    # First 3: lengths
    for axis in 'XYZ':
        params.create_dimension(f'{name}_Trans_{axis}', 'LENGTH', 0)
    # Next 3: angles
    for axis in 'XYZ':
        params.create_dimension(f'{name}_Rot_{axis}', 'ANGLE', 0)

    part.update()
    output['data'] = f'6 parameters created for "{name}"'
    return output


# --- Section 3: Add Geometric Set ---
def add_geometric_set(name):
    pt_doc, part, output = _ctx()
    if output['errors']:
        return output

    gs = part.hybrid_bodies.add()
    gs.name = f'{name}_GeoSet'
    part.update()
    output['data'] = f'Geometric Set "{name}_GeoSet" created'
    return output


# --- Section 4: Add Point ---
def add_point(name):
    pt_doc, part, output = _ctx()
    if output['errors']:
        return output

    try:
        gs = part.hybrid_bodies.item(f'{name}_GeoSet')
    except CATIAApplicationException:
        output['errors'].append(f'Geometric Set "{name}_GeoSet" not found.')
        return output

    point = part.hybrid_shape_factory.add_new_point_coord(0, 0, 0)
    point.name = f'{name}_Point'
    gs.append_hybrid_shape(point)
    part.update()
    output['data'] = f'Point "{name}_Point" created'
    return output


# --- Section 5: Bind Point X/Y/Z to Trans_X/Y/Z (via CATScript macro) ---
def add_point_formulas(name):
    pt_doc, part, output = _ctx()
    if output['errors']:
        return output

    gs_name = f'{name}_GeoSet'
    point_name = f'{name}_Point'

    try:
        gs = part.hybrid_bodies.item(gs_name)
        point = gs.hybrid_shapes.item(point_name)
    except CATIAApplicationException:
        output['errors'].append(f'Point "{point_name}" not found in "{gs_name}".')
        return output

    macro = f'''
Sub CATMain()
    On Error Resume Next
    Dim partDoc
    Set partDoc = CATIA.ActiveDocument
    Dim part1
    Set part1 = partDoc.Part
    Dim params
    Set params = part1.Parameters
    Dim rels
    Set rels = part1.Relations
    Dim fso
    Set fso = CreateObject("Scripting.FileSystemObject")
    Dim log
    Set log = fso.CreateTextFile("{MACRO_DIR.as_posix()}/{name}_point_formulas.log", True)

    Dim axes
    axes = Array("X", "Y", "Z")
    Dim i
    For i = 0 To 2
        Dim targetPath, formulaName, body
        targetPath = "{gs_name}\\{point_name}\\" & axes(i)
        formulaName = "Formula.{name}_" & axes(i)
        body = "`{name}_Trans_" & axes(i) & "`"

        Dim target
        Set target = params.Item(targetPath)
        If Err.Number <> 0 Then
            log.WriteLine "param " & targetPath & " not found: " & Err.Description
            Err.Clear
        Else
            Dim formula1
            Set formula1 = rels.CreateFormula(formulaName, "", target, body)
            If Err.Number <> 0 Then
                log.WriteLine "CreateFormula " & formulaName & " failed: " & Err.Description
                Err.Clear
            Else
                formula1.Modify body
                If Err.Number <> 0 Then
                    log.WriteLine "Modify " & formulaName & " failed: " & Err.Description
                    Err.Clear
                End If
            End If
        End If
    Next

    part1.Update
    partDoc.Save
    log.WriteLine "done"
    log.Close
End Sub
'''

    MACRO_DIR.mkdir(parents=True, exist_ok=True)
    macro_path = MACRO_DIR / f'{name}_point_formulas.CATScript'
    macro_path.write_text(macro, encoding='utf-8')

    try:
        ss = pt_doc.application.system_service
        ss.execute_script(str(MACRO_DIR), 1, macro_path.name, 'CATMain', [])
        output['data']['point_formulas'] = f'Formulas bound: {point_name} X/Y/Z -> {name}_Trans_X/Y/Z'
    except Exception as e:
        output['errors'].append(f'Macro execution failed: {e}')

    return output


# --- Section 6: Add Axis System ---
def add_axis_system(name):
    pt_doc, part, output = _ctx()
    if output['errors']:
        return output

    gs_name = f'{name}_GeoSet'
    point_name = f'{name}_Point'

    try:
        gs = part.hybrid_bodies.item(gs_name)
    except CATIAApplicationException:
        output['errors'].append(f'Geometric Set "{gs_name}" not found.')
        return output

    try:
        point = gs.hybrid_shapes.item(point_name)
    except CATIAApplicationException:
        output['errors'].append(f'Point "{point_name}" not found in "{gs_name}".')
        return output

    ref = part.create_reference_from_object(point)

    axis = part.axis_systems.add()
    axis.name = f'{name}_Axissystem'

    axis.com_object.Type = 0          # Standard (Absolut)
    axis.com_object.OriginType = 0    # ByPoint

    # Set origin via the pycatia wrapper — handles Reference marshalling
    try:
        axis.put_origin(ref)
    except Exception:
        try:
            axis.origin_point = ref
        except Exception as e:
            output['errors'].append(f'Could not set axis origin: {e}')
            return output

    part.update()
    output['data'] = f'Axis system "{axis.name}" created with origin "{point_name}".'
    return output


# --- Section 7: Add xyz Turns to all bodies + bind Rot_X/Y/Z ---
def add_turns(name):
    pt_doc, part, output = _ctx()
    if output['errors']:
        return output

    gs_name = f'{name}_GeoSet'
    point_name = f'{name}_Point'

    try:
        gs = part.hybrid_bodies.item(gs_name)
        point = gs.hybrid_shapes.item(point_name)
    except CATIAApplicationException:
        output['errors'].append(f'"{point_name}" not found in "{gs_name}".')
        return output

    hsf = part.hybrid_shape_factory
    sf = part.shape_factory
    ref_point = part.create_reference_from_object(point)

    # axis lines through the point (real length so update succeeds)
    dir_x = hsf.add_new_direction_by_coord(1, 0, 0)
    dir_y = hsf.add_new_direction_by_coord(0, 1, 0)
    dir_z = hsf.add_new_direction_by_coord(0, 0, 1)
    line_x = hsf.add_new_line_pt_dir(ref_point, dir_x, 0, 1000, False)
    line_y = hsf.add_new_line_pt_dir(ref_point, dir_y, 0, 1000, False)
    line_z = hsf.add_new_line_pt_dir(ref_point, dir_z, 0, 1000, False)
    line_x.name = f'{name}_Axis_X'
    line_y.name = f'{name}_Axis_Y'
    line_z.name = f'{name}_Axis_Z'
    gs.append_hybrid_shape(line_x)
    gs.append_hybrid_shape(line_y)
    gs.append_hybrid_shape(line_z)
    part.update()

    ref_axis_x = part.create_reference_from_object(line_x)
    ref_axis_y = part.create_reference_from_object(line_y)
    ref_axis_z = part.create_reference_from_object(line_z)

    # 3 rotates per body; body is implicit via in_work_object
    bodies = part.bodies
    for i in range(1, bodies.count + 1):
        body = bodies.item(i)
        part.in_work_object = body
        for axis, ref_axis in (('X', ref_axis_x), ('Y', ref_axis_y), ('Z', ref_axis_z)):
            try:
                turn = sf.add_new_rotate2(ref_axis, 0)
                turn.name = f'{body.name}_Turn_{axis}'
            except Exception as e:
                output['errors'].append(f'Rotate {axis} on {body.name} failed: {e}')
    part.update()

    # macro: bind each rotate's angle parameter to {name}_Rot_X/Y/Z
    macro = f'''
Sub CATMain()
    On Error Resume Next
    Dim partDoc
    Set partDoc = CATIA.ActiveDocument
    Dim part1
    Set part1 = partDoc.Part
    Dim params
    Set params = part1.Parameters
    Dim rels
    Set rels = part1.Relations
    Dim fso
    Set fso = CreateObject("Scripting.FileSystemObject")
    Dim log
    Set log = fso.CreateTextFile("{MACRO_DIR.as_posix()}/{name}_turns.log", True)

    Dim axes
    axes = Array("X", "Y", "Z")
    Dim bi, ai
    For bi = 1 To part1.Bodies.Count
        Dim body
        Set body = part1.Bodies.Item(bi)
        For ai = 0 To 2
            Dim turnName, formulaName, fbody
            turnName = body.Name & "_Turn_" & axes(ai)
            formulaName = "Formula.{name}_" & body.Name & "_" & axes(ai)
            fbody = "`{name}_Rot_" & axes(ai) & "`"

            Dim turn, angleParam
            Set turn = body.Shapes.Item(turnName)
            If Err.Number <> 0 Then
                log.WriteLine "turn " & turnName & " not found: " & Err.Description
                Err.Clear
            Else
                Set angleParam = Nothing
                Set angleParam = turn.Angle
                If angleParam Is Nothing Then Set angleParam = turn.AngleValue
                If angleParam Is Nothing Then Set angleParam = turn.RotationAngle
                Err.Clear
                If angleParam Is Nothing Then
                    log.WriteLine "no angle param on " & turnName
                Else
                    Dim formula1
                    Set formula1 = rels.CreateFormula(formulaName, "", angleParam, fbody)
                    If Err.Number <> 0 Then
                        log.WriteLine "CreateFormula " & formulaName & " failed: " & Err.Description
                        Err.Clear
                    Else
                        formula1.Modify fbody
                        If Err.Number <> 0 Then
                            log.WriteLine "Modify " & formulaName & " failed: " & Err.Description
                            Err.Clear
                        End If
                    End If
                End If
            End If
        Next
    Next

    part1.Update
    partDoc.Save
    log.WriteLine "done"
    log.Close
End Sub
'''

    MACRO_DIR.mkdir(parents=True, exist_ok=True)
    macro_path = MACRO_DIR / f'{name}_turns.CATScript'
    macro_path.write_text(macro, encoding='utf-8')

    try:
        ss = pt_doc.application.system_service
        ss.execute_script(str(MACRO_DIR), 1, macro_path.name, 'CATMain', [])
        output['data']['turns'] = f'Rotates added to {bodies.count} bodies, bound to {name}_Rot_X/Y/Z'
    except Exception as e:
        output['errors'].append(f'Macro execution failed: {e}')

    return output


# --- Section 8: Add xyz Translations to all bodies + bind Trans_X/Y/Z ---
def add_translations(name):
    pt_doc, part, output = _ctx()
    if output['errors']:
        return output

    gs_name = f'{name}_GeoSet'
    point_name = f'{name}_Point'

    try:
        gs = part.hybrid_bodies.item(gs_name)
    except CATIAApplicationException:
        output['errors'].append(f'Geometric Set "{gs_name}" not found.')
        return output

    try:
        point = gs.hybrid_shapes.item(point_name)
    except CATIAApplicationException:
        output['errors'].append(f'Point "{point_name}" not found.')
        return output

    hsf = part.hybrid_shape_factory
    sf = part.shape_factory
    ref_point = part.create_reference_from_object(point)

    # axis lines through the point (real length so update doesn't fail)
    dir_x = hsf.add_new_direction_by_coord(1, 0, 0)
    dir_y = hsf.add_new_direction_by_coord(0, 1, 0)
    dir_z = hsf.add_new_direction_by_coord(0, 0, 1)

    line_x = hsf.add_new_line_pt_dir(ref_point, dir_x, 0, 1000, False)
    line_y = hsf.add_new_line_pt_dir(ref_point, dir_y, 0, 1000, False)
    line_z = hsf.add_new_line_pt_dir(ref_point, dir_z, 0, 1000, False)
    line_x.name = f'{name}_Axis_X'
    line_y.name = f'{name}_Axis_Y'
    line_z.name = f'{name}_Axis_Z'
    gs.append_hybrid_shape(line_x)
    gs.append_hybrid_shape(line_y)
    gs.append_hybrid_shape(line_z)

    part.update()

    bodies = part.bodies
    for i in range(1, bodies.count + 1):
        body = bodies.item(i)
        part.in_work_object = body
        for axis, direction in (('X', dir_x), ('Y', dir_y), ('Z', dir_z)):
            try:
                trans = sf.add_new_translate2(direction, 0)
                trans.name = f'{body.name}_Trans_{axis}'
            except Exception as e:
                output['errors'].append(
                    f'Translate {axis} on {body.name} failed: {e}')

    part.update()

    # --- bind each translate's distance to {name}_Trans_* via macro ---
    macro = f'''
Sub CATMain()
    On Error Resume Next
    Dim partDoc
    Set partDoc = CATIA.ActiveDocument
    Dim part1
    Set part1 = partDoc.Part
    Dim params
    Set params = part1.Parameters
    Dim rels
    Set rels = part1.Relations
    Dim fso
    Set fso = CreateObject("Scripting.FileSystemObject")
    Dim log
    Set log = fso.CreateTextFile("{MACRO_DIR.as_posix()}/{name}_trans_formulas.log", True)

    Dim axes
    axes = Array("X", "Y", "Z")

    Dim bi, body
    For bi = 1 To part1.Bodies.Count
        Set body = part1.Bodies.Item(bi)
        Dim ai
        For ai = 0 To 2
            Dim transName, formulaName, fbody
            transName = body.Name & "_Trans_" & axes(ai)
            formulaName = "Formula.{name}_" & body.Name & "_" & axes(ai)
            fbody = "`{name}_Trans_" & axes(ai) & "`"

            Dim trans, distParam
            Set trans = Nothing
            Set trans = body.Shapes.Item(transName)
            If Err.Number <> 0 Or trans Is Nothing Then
                log.WriteLine "translate " & transName & " not found: " & Err.Description
                Err.Clear
            Else
                Set distParam = Nothing
                Set distParam = trans.Distance
                If distParam Is Nothing Then Set distParam = trans.Length
                If distParam Is Nothing Then Set distParam = trans.Offset
                If distParam Is Nothing Then
                    log.WriteLine "no distance param on " & transName
                Else
                    Dim formula1
                    Set formula1 = rels.CreateFormula(formulaName, "", distParam, fbody)
                    If Err.Number <> 0 Then
                        log.WriteLine "CreateFormula " & formulaName & ": " & Err.Description
                        Err.Clear
                    Else
                        formula1.Modify fbody
                        If Err.Number <> 0 Then
                            log.WriteLine "Modify " & formulaName & ": " & Err.Description
                            Err.Clear
                        End If
                    End If
                End If
            End If
        Next
    Next

    part1.Update
    partDoc.Save
    log.WriteLine "done"
    log.Close
End Sub
'''

    MACRO_DIR.mkdir(parents=True, exist_ok=True)
    macro_path = MACRO_DIR / f'{name}_trans_formulas.CATScript'
    macro_path.write_text(macro, encoding='utf-8')

    try:
        ss = pt_doc.application.system_service
        ss.execute_script(
            str(MACRO_DIR),          # i_library_path (directory)
            1,                       # i_library_type (directory library)
            macro_path.name,         # i_macro_name
            'CATMain',               # i_function_name
            [],                      # i_parameters
        )
    except Exception as e:
        output['errors'].append(f'Macro execution failed: {e}')
        return output

    output['data'] = {'name': name}
    return output
