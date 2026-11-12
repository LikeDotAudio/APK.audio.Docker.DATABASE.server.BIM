# Part of the APK.audio project — http://APK.audio — made by Anthony Kuzub
# MIT Licence. Free, for everyone, for ever. Full text in LICENSE at the root.
"""IFC IN: read an ISO 10303-21 file and turn its IFC type(s) into apk.bim.part/1 (bim-core-7).

Two layers, standard library only:

1. A STEP reader / writer — the Python twin of contracts/src/ifc/step.ts (same value kinds, same
   string escapes, same layout), held to the same vectors (contracts/vectors/ifc/: the part files
   round-trip byte-identically, and the reader agrees with IfcOpenShell's expected.json):

       'text'          -> str ('' quotes and \\X2\\ \\X4\\ \\X\\ \\S\\ escapes decoded)
       12, -3          -> int (STEP INTEGER)
       1.  0.5  1.E-05 -> Real(value, raw)   (raw keeps the exact lexeme)
       .SINK.          -> Enum('SINK')
       #12             -> Ref(12)
       $               -> None
       *               -> DERIVED
       (a,b)           -> list
       IFCLABEL('x')   -> Typed('IFCLABEL', 'x')
       "0FF"           -> Binary('0FF')

   parse_step(text) -> StepFile(header, entities, by_id); write_step(file); get_psets(file, entity);
   ports(file, element); connections(file). Geometry is not interpreted, except the one box below.

2. The importer — `parts_from_ifc(text)` / `part_from_ifc(text)`: every IfcTypeProduct with a maker
   becomes a part (a foreign file with only occurrences gives their IfcRelDefinesByType types):

       Pset_ManufacturerTypeInformation   manufacturer / model / name / part_number
       APK_Part                           id, category, class, symbol, physical.mount (ours)
       the type entity + PredefinedType   category / class by the REVERSE of the vendored hub mapping
       + ElementType                      (foreign), and the ifc block's entity / predefined_type /
                                          element_type only where the mapping would not give them back
       Pset_ElectricalDeviceCommon, class Psets, APK_ sets, Qto_*.GrossWeight
                                          the ISO-named ifc block; the old power.* / weight_kg are
                                          derived from it (owner decision 2, bim/ifc_block.py)
       APK_AVDevice.RackUnits             physical.rack_units
       RepresentationMaps box             physical width / depth / height (mm, from the file's units)
       nested IfcDistributionPort         ports: the terminals ifc.py expanded fold back into rows
                                          (one APK_Terminal set per row), count = terminals, labels
                                          from the names that are not '<group> <n>', connector =
                                          the closed vocabulary's id for (ConnectionSubtype,
                                          ElectricalConnectionType, ConnectionGender)

   Round trip (tests/test_ifc_read.py): normalise(part_from_ifc(ifc.build(p))) == carried(normalise(p))
   for every part, where `carried()` is the part minus what ifc.py does not write (CARRIED_GAPS below:
   native-only keys, a partial box, a connector's own spelling, ...). Everything ifc.py writes comes back.

A foreign file's Psets are kept where the IFC4X3 template knows the set and the property (the
vendored bim/data/ifc_schema.json); anything else is dropped and named in the import report.

The modules (ROAD-3771): layer 1 is bim/ifc_step.py; layer 2 is bim/ifc_read_file.py (the file, its units and
values, the reverse mapping), bim/ifc_read_ports.py (ports folded back into rows), bim/ifc_read_types.py (the
type -> part, parts_from_ifc) and bim/ifc_read_carried.py (carried / gaps). Every name stays importable from here.
"""
from .ifc_step import (  # noqa: F401
    Binary, DERIVED, Entity, Enum, Real, Record, Ref, StepError, StepFile, Typed, _Derived, _ENUM, _KEYWORD,
    _NUM, _PLAIN, _REF, _Reader, _TYPE_OBJECT, _WS, _arg, _definition_props, _property_value, _refs_in,
    _write_record, connections, deref, encode_string, entities_by_type, format_real, get_psets,
    inverse_index, is_type_object, parse_step, ports, referrers, schema_of, unwrap, write_entity, write_step,
    write_value,
)
from .ifc_read_file import (  # noqa: F401
    NATIVE_ONLY, _File, _PREFIX, _json_value, _minimal_block_type, _num, _plain, _rule_word, _same_type,
    _template, reverse_mapping,
)
from .ifc_read_ports import (  # noqa: F401
    _fallback_name, _fold_row, _port_sets, _reverse_flow, _reverse_system, _rows, _split_subtypes,
    connector_from_words,
)
from .ifc_read_types import (  # noqa: F401
    _PLACE, _attr, _body_box, _entity_name, _frame_pairs, _is_frame, _kit, _library_apk_part, _type_part,
    _types, part_from_ifc, parts_from_ifc,
)
from .ifc_read_carried import CARRIED_GAPS, _carried, _carried_row, _readback, carried, gaps  # noqa: F401

