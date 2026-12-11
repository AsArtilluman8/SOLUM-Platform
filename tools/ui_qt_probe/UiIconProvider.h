#pragma once
#include <QQuickImageProvider>
#include <QSvgRenderer>
#include <QPainter>
#include <QFile>
#include <QRegularExpression>
#include <algorithm>

// Recolor the pinned SVG, not a replacement drawing or a per-frame effect.
// QML Image cache owns rasterized thumbnails; requests are bounded to128px.
class UiIconProvider final : public QQuickImageProvider {
public:
    explicit UiIconProvider(const QString &path):QQuickImageProvider(QQuickImageProvider::Image){
        QFile file(path);if(file.open(QIODevice::ReadOnly)&&file.size()<8192)m_folder=file.readAll();
    }
    QImage requestImage(const QString &id,QSize *size,const QSize &requested) override {
        if(!QRegularExpression("^folder/[0-9a-fA-F]{6}$").match(id).hasMatch()||m_folder.isEmpty())return {};
        auto svg=m_folder;const auto color=("#"+id.mid(7)).toUtf8();
        if(svg.contains("currentColor"))svg.replace("currentColor",color);
        else svg.replace("<svg ","<svg fill=\""+color+"\" ");
        QSvgRenderer renderer(svg);if(!renderer.isValid())return {};
        QSize extent(std::clamp(requested.width()>0?requested.width():96,16,128),std::clamp(requested.height()>0?requested.height():96,16,128));
        QImage image(extent,QImage::Format_ARGB32_Premultiplied);image.fill(Qt::transparent);
        QPainter painter(&image);renderer.render(&painter);painter.end();if(size)*size=extent;return image;
    }
private:
    QByteArray m_folder;
};
