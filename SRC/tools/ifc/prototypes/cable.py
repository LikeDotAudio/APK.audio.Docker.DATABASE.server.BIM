import ifcopenshell, ifcopenshell.api as A, ifcopenshell.validate as V, ifcopenshell.util.system as US, ifcopenshell.util.element as UE
f=ifcopenshell.file(schema='IFC4')
p=A.run('root.create_entity',f,ifc_class='IfcProject',name='rig')
A.run('unit.assign_unit',f)
site=A.run('root.create_entity',f,ifc_class='IfcSite',name='S');bld=A.run('root.create_entity',f,ifc_class='IfcBuilding',name='B');st=A.run('root.create_entity',f,ifc_class='IfcBuildingStorey',name='L1');sp=A.run('root.create_entity',f,ifc_class='IfcSpace',name='Studio A')
A.run('aggregate.assign_object',f,products=[site],relating_object=p);A.run('aggregate.assign_object',f,products=[bld],relating_object=site);A.run('aggregate.assign_object',f,products=[st],relating_object=bld);A.run('aggregate.assign_object',f,products=[sp],relating_object=st)
def dev(cls,name,tag,pt):
    t=A.run('root.create_entity',f,ifc_class=cls+'Type',name=name,predefined_type=pt)
    o=A.run('root.create_entity',f,ifc_class=cls,name=tag,predefined_type=pt); o.Tag=tag
    A.run('type.assign_type',f,related_objects=[o],relating_type=t)
    A.run('spatial.assign_container',f,products=[o],relating_structure=sp)
    return o
def port(el,name,flow,sys,ct,g):
    pr=A.run('system.add_port',f,element=el); pr.Name=name; pr.FlowDirection=flow; pr.PredefinedType='CABLE'; pr.SystemType=sys
    ps=A.run('pset.add_pset',f,product=pr,name='Pset_DistributionPortTypeCable'); A.run('pset.edit_pset',f,pset=ps,properties={'ConnectionType':'XLR','ConnectionGender':g,'ConnectionSubtype':'X3S'})
    return pr
dsp=dev('IfcAudioVisualAppliance','DSP 8x4','DSP-01','SWITCHER'); amp=dev('IfcAudioVisualAppliance','Amp','AMP-01','AMPLIFIER')
pb=dev('IfcJunctionBox','Canare CAN-1749','PB01','DATA')
po=port(dsp,'OUT 1','SOURCE','AUDIOVISUAL','XLR','MALE'); pi=port(amp,'IN 1','SINK','AUDIOVISUAL','XLR','FEMALE')
ct=A.run('root.create_entity',f,ifc_class='IfcCableSegmentType',name='Belden 1800F',predefined_type='CABLESEGMENT')
c=A.run('root.create_entity',f,ifc_class='IfcCableSegment',name='W-001',predefined_type='CABLESEGMENT'); c.Tag='W-001'
A.run('type.assign_type',f,related_objects=[c],relating_type=ct); A.run('spatial.assign_container',f,products=[c],relating_structure=sp)
qto=A.run('pset.add_qto',f,product=c,name='Qto_CableSegmentBaseQuantities'); A.run('pset.edit_qto',f,qto=qto,properties={'Length':13716.0})
ps=A.run('pset.add_pset',f,product=c,name='Pset_CableSegmentTypeCommon'); A.run('pset.edit_pset',f,pset=ps,properties={'Status':'NEW','Reference':'W-001'})
ca=port(c,'A','SOURCEANDSINK','AUDIOVISUAL','XLR','FEMALE'); cb=port(c,'B','SOURCEANDSINK','AUDIOVISUAL','XLR','MALE')
A.run('system.connect_port',f,port1=po,port2=ca); A.run('system.connect_port',f,port1=cb,port2=pi)
fit=A.run('root.create_entity',f,ifc_class='IfcCableFitting',name='XLR-F to TRS',predefined_type='TRANSITION')
tray=A.run('root.create_entity',f,ifc_class='IfcCableCarrierSegment',name='Tray',predefined_type='CABLETRAYSEGMENT')
sysm=A.run('system.add_system',f,ifc_class='IfcDistributionSystem'); sysm.PredefinedType='AUDIOVISUAL'
A.run('system.assign_system',f,products=[dsp,amp,c],system=sysm)
custom=A.run('pset.add_pset',f,product=c,name='APK_Cable'); A.run('pset.edit_pset',f,pset=custom,properties={'PullStatus':'Terminated','JacketColour':'Purple'})
l=V.json_logger(); V.validate(f,l); print('errors',len(l.statements)); [print(x) for x in l.statements[:10]]
# wirelist query
for cab in f.by_type('IfcCableSegment'):
    ends=[]
    for pr in US.get_ports(cab):
        for o in US.get_connected_to(pr)+US.get_connected_from(pr):
            ends.append((US.get_port_element(o).Tag,o.Name))
    print('WIRELIST',cab.Tag,UE.get_type(cab).Name,ends)
print(US.get_connected_port.__doc__ is not None)
print([n for n in dir(US) if not n.startswith('_')])
for cab in f.by_type('IfcCableSegment'):
    for pr in US.get_ports(cab):
        o=US.get_connected_port(pr); print(cab.Tag,pr.Name,'->',US.get_port_element(o).Tag if o else None, o.Name if o else None)
print(len(f.by_type('IfcRelConnectsPorts')))
f.write(S+'/cab.ifc') if False else None
for r in f.by_type('IfcRelConnectsPorts'): print(r.RelatingPort.Name, r.RelatedPort.Name)
