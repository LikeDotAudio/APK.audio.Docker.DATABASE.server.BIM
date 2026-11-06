import ifcopenshell, ifcopenshell.api as A, ifcopenshell.validate as V, ifcopenshell.util.placement as UP
import numpy as np
f=A.run('project.create_file',version='IFC4')
pr=A.run('root.create_entity',f,ifc_class='IfcProject',name='Rig')
A.run('unit.assign_unit',f)  # defaults
ctx=A.run('context.add_context',f,context_type='Model')
site=A.run('root.create_entity',f,ifc_class='IfcSite',name='Site')
bld=A.run('root.create_entity',f,ifc_class='IfcBuilding',name='Bldg')
st=A.run('root.create_entity',f,ifc_class='IfcBuildingStorey',name='L1')
sp=A.run('root.create_entity',f,ifc_class='IfcSpace',name='Machine Room',predefined_type='INTERNAL')
A.run('aggregate.assign_object',f,relating_object=pr,products=[site])
A.run('aggregate.assign_object',f,relating_object=site,products=[bld])
A.run('aggregate.assign_object',f,relating_object=bld,products=[st])
A.run('aggregate.assign_object',f,relating_object=st,products=[sp])
rack=A.run('root.create_entity',f,ifc_class='IfcElementAssembly',name='RACK-01',predefined_type='USERDEFINED')
rack.ObjectType='EquipmentRack'; rack.AssemblyPlace='FACTORY'
A.run('spatial.assign_container',f,relating_structure=sp,products=[rack])
ft=A.run('root.create_entity',f,ifc_class='IfcFurnitureType',name='Middle Atlantic 44U',predefined_type='USERDEFINED'); ft.ElementType='EquipmentRack'
frame=A.run('root.create_entity',f,ifc_class='IfcFurniture',name='RACK-01 frame',predefined_type='USERDEFINED')
A.run('type.assign_type',f,related_objects=[frame],relating_type=ft)
at=A.run('root.create_entity',f,ifc_class='IfcAudioVisualApplianceType',name='Amp 4x1200',predefined_type='AMPLIFIER')
amp=A.run('root.create_entity',f,ifc_class='IfcAudioVisualAppliance',name='AMP-A',predefined_type='AMPLIFIER')
A.run('type.assign_type',f,related_objects=[amp],relating_type=at)
pdut=A.run('root.create_entity',f,ifc_class='IfcElectricDistributionBoardType',name='PDU 8xC13',predefined_type='USERDEFINED'); pdut.ElementType='PDU'
pdu=A.run('root.create_entity',f,ifc_class='IfcElectricDistributionBoard',name='PDU-A',predefined_type='USERDEFINED')
A.run('type.assign_type',f,related_objects=[pdu],relating_type=pdut)
upst=A.run('root.create_entity',f,ifc_class='IfcElectricFlowStorageDeviceType',name='UPS 3000VA',predefined_type='UPS')
ups=A.run('root.create_entity',f,ifc_class='IfcElectricFlowStorageDevice',name='UPS-1',predefined_type='UPS')
A.run('type.assign_type',f,related_objects=[ups],relating_type=upst)
scr=A.run('root.create_entity',f,ifc_class='IfcMechanicalFastener',name='Rack screw 10-32 Robertson',predefined_type='SCREW'); scr.ObjectType='Robertson square-drive'; scr.NominalDiameter=4.83; scr.NominalLength=19.05
ear=A.run('root.create_entity',f,ifc_class='IfcDiscreteAccessory',name='Rack ear',predefined_type='BRACKET')
A.run('aggregate.assign_object',f,relating_object=rack,products=[frame,amp,pdu,ups,ear,scr])
m=np.eye(4); m[2,3]=(34-1)*44.45
A.run('geometry.edit_object_placement',f,product=amp,matrix=m)
# ports
p1=A.run('system.add_port',f,element=pdu); p1.FlowDirection='SOURCE'; p1.PredefinedType='CABLE'; p1.SystemType='ELECTRICAL'
p2=A.run('system.add_port',f,element=amp); p2.FlowDirection='SINK'; p2.PredefinedType='CABLE'; p2.SystemType='ELECTRICAL'
A.run('system.connect_port',f,port1=p1,port2=p2,direction='SOURCE')
ck=A.run('system.add_system',f,ifc_class='IfcDistributionCircuit'); ck.Name='EP1-7'; ck.PredefinedType='ELECTRICAL'
A.run('system.assign_system',f,products=[pdu,amp],system=ck)
ps=A.run('pset.add_pset',f,product=amp,name='Pset_ElectricalDeviceCommon')
A.run('pset.edit_pset',f,pset=ps,properties={'RatedVoltage':120.0,'ConductorFunction':'PHASE_L1'})
q=A.run('pset.add_qto',f,product=at,name='Qto_AudioVisualApplianceBaseQuantities')
A.run('pset.edit_qto',f,qto=q,properties={'GrossWeight':18.5})
ps=A.run('pset.add_pset',f,product=rack,name='APK_Rack'); A.run('pset.edit_pset',f,pset=ps,properties={'RackUnits':44})
wall=A.run('root.create_entity',f,ifc_class='IfcWall',name='W1')
A.run('spatial.assign_container',f,relating_structure=st,products=[wall])
spk=A.run('root.create_entity',f,ifc_class='IfcAudioVisualAppliance',name='SPK1',predefined_type='SPEAKER')
A.run('spatial.assign_container',f,relating_structure=sp,products=[spk])
f.createIfcRelConnectsElements(ifcopenshell.guid.new(),None,'mounted',None,None,wall,spk)
f.createIfcRelSpaceBoundary(ifcopenshell.guid.new(),None,None,None,sp,wall,None,'PHYSICAL','INTERNAL')
f.write('rack.ifc')
import logging; l=ifcopenshell.validate.json_logger(); V.validate(f,l); print('errors',len(l.statements)); [print(s) for s in l.statements[:10]]
print(f.schema, len(list(f)))
