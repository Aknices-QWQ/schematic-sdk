const name = 'SchematicSDK-Phase0-' + Date.now();
const id = await eda.dmt_Project.createProject(name, name, undefined, undefined, undefined, undefined, 'eprj3');
if (!id || !(await eda.dmt_Project.openProject(id)) || !(await eda.dmt_Project.waitForReady(id, 15000))) throw Error('project not ready: ' + id);
const schematic = await eda.dmt_Schematic.createSchematic();
if (!schematic || !(await eda.dmt_Project.waitForReady(id, 15000))) throw Error('schematic not ready');
const info = await eda.dmt_Schematic.getSchematicInfo(schematic);
const page = info.page[0];
const tab = await eda.dmt_EditorControl.openDocument(page.uuid);
if (!tab || !(await eda.dmt_EditorControl.waitForDocumentReady(tab, 15000))) throw Error('page not ready');
const results = [];
for (const code of ['C21190', 'C2286', 'C72038']) {
    try { results.push([code, await eda.lib_Device.getByLcscIds(code)]); }
    catch (e) { results.push([code, String(e)]); }
}
return {name, id, info, persisted: await eda.sch_SourceDocument.waitForPersistReady({projectId:id}), results};
