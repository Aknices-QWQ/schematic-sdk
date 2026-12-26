const id = 'edb1b0924829f616d554c953e3e220deceb6064990e4d22b15e825f82294a904';
const schematicName = 'Schematic1_1';
const pageName = 'P1';
const device = await eda.lib_Device.getByLcscIds('C21190', undefined, false);
if (!device?.libraryUuid) throw Error('device lookup failed');
const added = await eda.sch_SourcePrimitiveComponent.add({projectId:id, schematicName, pageName,
    libraryUuid:device.libraryUuid, name:device.name, x:400, y:400, designator:'R901'});
if (!added?.ok) throw Error(JSON.stringify(added));
const saved = await eda.sch_SourceDocument.waitForPersistReady({projectId:id});
return {device:{name:device.name,libraryUuid:device.libraryUuid}, added, saved};
