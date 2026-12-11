#pragma once
#include <QString>
#include <QStringList>
#include <QVariantMap>
#include <QVariantList>

// Presentation metadata, NOT another operation dispatcher or value store.
// Keep existing SolumAuthoringOperationV1 PropertyKey/EditorHint semantics.
struct UiPropertyDescriptor {
    QString id, label, type, valueType;
    QString owner="UI_PROBE_FIXTURE", operation="PROBE_SET";
    QString unit, readOnlyReason;
    double minimum=0,maximum=1,step=0;
    bool readOnly=false;
    QVariantList choices;
    QStringList presentations;
    QVariantMap map() const {
        return {{"schemaVersion",1},{"id",id},{"label",label},{"type",type},
            {"valueType",valueType},{"owner",owner},{"operationId",operation},
            {"unit",unit},{"min",minimum},{"max",maximum},{"step",step},
            {"readOnly",readOnly},{"readOnlyReason",readOnlyReason},
            {"choices",choices},{"presentations",presentations}};
    }
};
