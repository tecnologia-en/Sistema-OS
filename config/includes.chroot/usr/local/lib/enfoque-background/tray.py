"""Native GTK background drawer: SNI/DBusMenu and safe legacy app shortcuts.
Lives in the existing desktop shell; no additional polling daemon.
"""
import os
import subprocess
from pathlib import Path
from gi.repository import Gtk, Gdk, GLib, Gio, GdkPixbuf

WATCHER_XML = """<node><interface name="org.kde.StatusNotifierWatcher">
<method name="RegisterStatusNotifierItem"><arg type="s" direction="in"/></method>
<method name="RegisterStatusNotifierHost"><arg type="s" direction="in"/></method>
<property name="RegisteredStatusNotifierItems" type="as" access="read"/>
<property name="IsStatusNotifierHostRegistered" type="b" access="read"/>
<property name="ProtocolVersion" type="i" access="read"/>
<signal name="StatusNotifierItemRegistered"><arg type="s"/></signal>
<signal name="StatusNotifierItemUnregistered"><arg type="s"/></signal>
<signal name="StatusNotifierHostRegistered"/>
</interface></node>"""


def laptop_backlight(power=Path("/sys/class/power_supply"),
                     backlights=Path("/sys/class/backlight")):
    """Only a present battery plus a real adjustable display enables the slider."""
    try:
        battery = any((p/"type").read_text().strip() == "Battery" and
                      (not (p/"present").exists() or (p/"present").read_text().strip() == "1")
                      for p in power.iterdir() if (p/"type").exists())
        if not battery:
            return None
        for p in sorted(backlights.iterdir()):
            maximum = int((p/"max_brightness").read_text())
            current = int((p/"brightness").read_text())
            if maximum > 0:
                return p.name, max(0, min(100, round(current*100/maximum)))
    except (OSError, ValueError):
        pass
    return None


class BackgroundDrawer:
    def __init__(self, owner, window):
        self.owner, self.window = owner, window
        self.items = {}
        self.context_active=False
        self.context_menu=None
        self.context_generation=0
        self.root=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=9)
        self.root.set_border_width(12);window.add(self.root)
        def styled(w,c):
            w.get_style_context().add_class(c);return w
        header=Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL,spacing=8)
        head=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=2)
        title=styled(Gtk.Label(label="Em segundo plano",xalign=0),"enfoque-bg-header")
        self.count=styled(Gtk.Label(xalign=0),"enfoque-bg-count")
        head.pack_start(title,False,False,0);head.pack_start(self.count,False,False,0)
        header.pack_start(head,True,True,0)
        close=styled(Gtk.Button.new_from_icon_name("window-close-symbolic",Gtk.IconSize.MENU),"enfoque-bg-close")
        close.set_tooltip_text("Fechar");close.connect("clicked",lambda *_:window.hide())
        header.pack_end(close,False,False,0);self.root.pack_start(header,False,False,0)
        traycard=styled(Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=4),"enfoque-bg-card")
        self.root.pack_start(traycard,False,False,0)
        self.box=Gtk.FlowBox();self.box.set_selection_mode(Gtk.SelectionMode.NONE)
        self.box.set_min_children_per_line(1);self.box.set_max_children_per_line(4)
        self.box.set_homogeneous(True)
        self.box.set_valign(Gtk.Align.START)
        self.box.set_row_spacing(4);self.box.set_column_spacing(4)
        self.box.set_halign(Gtk.Align.FILL)
        self.scroll=Gtk.ScrolledWindow()
        self.scroll.set_policy(Gtk.PolicyType.NEVER,Gtk.PolicyType.AUTOMATIC)
        self.scroll.set_min_content_height(40);self.scroll.set_max_content_height(90)
        self.scroll.set_propagate_natural_height(False);self.scroll.add(self.box)
        traycard.pack_start(self.scroll,False,False,0)
        self.empty=styled(Gtk.Label(label="Nenhum aplicativo na bandeja",xalign=0),"enfoque-bg-count")
        traycard.pack_start(self.empty,False,False,0)
        self.brightness_box=styled(Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=5),"enfoque-bg-card")
        self.root.pack_start(self.brightness_box,False,False,0)
        row=Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL,spacing=7)
        sun=Gtk.Image.new_from_icon_name("display-brightness-symbolic",Gtk.IconSize.MENU)
        row.pack_start(sun,False,False,0)
        row.pack_start(styled(Gtk.Label(label="Brilho da tela",xalign=0),"enfoque-bg-section"),True,True,0)
        self.level=styled(Gtk.Label(),"enfoque-bg-level")
        row.pack_end(self.level,False,False,0)
        self.brightness_box.pack_start(row,False,False,0)
        self.scale=styled(Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL,1,100,1),"enfoque-bg-slider")
        self.scale.set_draw_value(False);self.scale.set_digits(0)
        self.scale.set_tooltip_text("Ajustar brilho da tela")
        self.scale_handler=self.scale.connect("value-changed",self.brightness_changed)
        self.brightness_box.pack_start(self.scale,False,False,0)
        self.error=styled(Gtk.Label(xalign=0),"enfoque-bg-count");self.error.set_line_wrap(True)
        self.error.set_no_show_all(True);self.brightness_box.pack_start(self.error,False,False,0)
        self.pending=None;self.brightness_generation=0
        self.window.connect("size-allocate",lambda *_:self.position())
        self.window.connect("hide",self.dismiss_context)
        self.legacy_shortcuts={}
        self.install_legacy_shortcuts()
        self.bus=Gio.bus_get_sync(Gio.BusType.SESSION,None)
        node=Gio.DBusNodeInfo.new_for_xml(WATCHER_XML)
        self.registration=self.bus.register_object("/StatusNotifierWatcher",node.interfaces[0],
                                                   self.method,self.property,None)
        self.name=Gio.bus_own_name_on_connection(self.bus,"org.kde.StatusNotifierWatcher",
                                                Gio.BusNameOwnerFlags.NONE,None,None)
        self.bus.signal_subscribe("org.freedesktop.DBus","org.freedesktop.DBus","NameOwnerChanged",
                                  "/org/freedesktop/DBus",None,Gio.DBusSignalFlags.NONE,self.name_changed)
        self.bus.signal_subscribe(None,"org.kde.StatusNotifierItem",None,None,None,
                                  Gio.DBusSignalFlags.NONE,self.item_changed)
        self.window.get_child().show_all()
        self.window.realize()
        self.changed()

    def property(self,conn,sender,path,interface,name):
        return {"RegisteredStatusNotifierItems":GLib.Variant("as",list(self.items)),
                "IsStatusNotifierHostRegistered":GLib.Variant("b",True),
                "ProtocolVersion":GLib.Variant("i",0)}.get(name)

    def method(self,conn,sender,path,interface,method,args,invocation):
        if method=="RegisterStatusNotifierItem":
            value=args.unpack()[0]
            service,path=(sender,value) if value.startswith("/") else (value,"/StatusNotifierItem")
            if not service or not Gio.dbus_is_name(service) or not GLib.Variant.is_object_path(path):
                invocation.return_dbus_error("org.kde.StatusNotifierWatcher.InvalidItem","Invalid item")
                return
            key=service+path
            if key not in self.items:
                button=Gtk.Button();button.set_size_request(42,42)
                button.set_halign(Gtk.Align.CENTER);button.set_valign(Gtk.Align.CENTER)
                button.get_style_context().add_class("enfoque-bg-icon")
                self.items[key]={"service":service,"path":path,"button":button,"props":{},"owner":sender}
                button.connect("button-press-event",self.activate,key)
                self.box.add(button);button.get_parent().show_all()
                self.update(key)
                self.bus.emit_signal(None,"/StatusNotifierWatcher","org.kde.StatusNotifierWatcher",
                                     "StatusNotifierItemRegistered",GLib.Variant("(s)",(key,)))
                self.changed()
        invocation.return_value(None)

    def name_changed(self,conn,sender,path,interface,signal,parameters):
        name,old,new=parameters.unpack()
        if not new:
            for key,item in list(self.items.items()):
                if name in (item["service"],item["owner"]):
                    parent=item["button"].get_parent()
                    if parent is not None: parent.destroy()
                    del self.items[key]
                    self.bus.emit_signal(None,"/StatusNotifierWatcher","org.kde.StatusNotifierWatcher",
                                         "StatusNotifierItemUnregistered",GLib.Variant("(s)",(key,)))
            self.changed()

    def item_changed(self,conn,sender,path,interface,signal,params):
        for key,item in list(self.items.items()):
            if item["path"]==path and sender in (item["service"],item["owner"]):
                self.update(key)

    def update(self,key):
        item=self.items.get(key)
        if not item:
            return
        def finished(conn,result):
            try:
                reply=conn.call_finish(result).unpack()[0]
                if self.items.get(key) is not item:
                    return
                item["props"]=reply
                image=Gtk.Image.new_from_icon_name(reply.get("IconName") or "application-x-executable",
                                                  Gtk.IconSize.LARGE_TOOLBAR)
                pixmaps=reply.get("IconPixmap",[])
                if not reply.get("IconName") and pixmaps:
                    w,h,data=min(pixmaps,key=lambda p:abs(p[0]-24))
                    if 0<w<=512 and 0<h<=512 and len(data)==w*h*4:
                        argb=bytes(data);rgba=bytes(c for i in range(0,len(argb),4)
                                                  for c in (*argb[i+1:i+4],argb[i]))
                        pix=GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(rgba),GdkPixbuf.Colorspace.RGB,
                                                           True,8,w,h,w*4)
                        image=Gtk.Image.new_from_pixbuf(pix.scale_simple(24,24,GdkPixbuf.InterpType.BILINEAR))
                if image.get_storage_type()==Gtk.ImageType.ICON_NAME: image.set_pixel_size(24)
                item["button"].set_image(image)
                item["button"].set_tooltip_text(reply.get("Title") or reply.get("Id") or "Aplicativo")
            except (GLib.Error,ValueError,TypeError):
                pass
        self.bus.call(item["service"],item["path"],"org.freedesktop.DBus.Properties","GetAll",
                      GLib.Variant("(s)",("org.kde.StatusNotifierItem",)),None,
                      Gio.DBusCallFlags.NONE,1500,None,finished)

    def activate(self,button,event,key):
        item=self.items.get(key)
        if not item:
            return False
        props=item["props"]
        menu=props.get("Menu")
        if menu and (event.button==3 or props.get("ItemIsMenu")):
            self.show_menu(item,menu,event)
        else:
            method={2:"SecondaryActivate",3:"ContextMenu"}.get(event.button,"Activate")
            self.bus.call(item["service"],item["path"],"org.kde.StatusNotifierItem",method,
                          GLib.Variant("(ii)",(int(event.x_root),int(event.y_root))),None,
                          Gio.DBusCallFlags.NONE,1500,None,None)
        return True

    def dismiss_context(self,*_):
        self.context_generation+=1
        self.context_active=False
        if self.context_menu is not None:
            menu=self.context_menu;self.context_menu=None
            menu.popdown();menu.destroy()

    def show_menu(self,item,path,event):
        self.dismiss_context()
        self.context_active=True
        self.context_generation+=1
        generation=self.context_generation
        event=event.copy()
        def finished(conn,result):
            if generation!=self.context_generation or not self.window.get_visible():
                return
            try:
                _,layout=conn.call_finish(result).unpack()
                menu=Gtk.Menu()
                def append(parent,node):
                    ident,props,children=node
                    if not props.get("visible",True):
                        return
                    if props.get("type")=="separator":
                        parent.append(Gtk.SeparatorMenuItem());return
                    action=Gtk.MenuItem.new_with_mnemonic(props.get("label","").replace("_","__").replace("&","_"))
                    action.set_sensitive(props.get("enabled",True));parent.append(action)
                    if children:
                        sub=Gtk.Menu();action.set_submenu(sub)
                        for child in children:
                            append(sub,child.unpack() if isinstance(child,GLib.Variant) else child)
                    else:
                        action.connect("activate",lambda *_: self.bus.call(
                            item["service"],path,"com.canonical.dbusmenu","Event",
                            GLib.Variant("(isvu)",(ident,"clicked",GLib.Variant("i",0),event.time)),
                            None,Gio.DBusCallFlags.NONE,1500,None,None))
                for child in layout[2]:
                    append(menu,child.unpack() if isinstance(child,GLib.Variant) else child)
                self.context_menu=menu
                def ended(*_):
                    if self.context_menu is menu:
                        self.context_menu=None
                        self.context_active=False
                        GLib.idle_add(lambda: (menu.destroy(),False)[1])
                menu.connect("deactivate",ended)
                menu.show_all();menu.popup_at_pointer(event)
            except (GLib.Error,ValueError,TypeError):
                self.context_active=False
        self.bus.call(item["service"],path,"com.canonical.dbusmenu","GetLayout",
                      GLib.Variant("(iias)",(0,3,[])),None,Gio.DBusCallFlags.NONE,1500,None,finished)

    def install_legacy_shortcuts(self):
        # A real running legacy tray app remains accessible without mapping its XEmbed windows.
        if "anydesk" in self.legacy_shortcuts:
            return
        app=Gio.DesktopAppInfo.new("anydesk.desktop")
        if app is None:
            return
        try:
            active=subprocess.run(["pgrep","-u",str(os.getuid()),"-f","/usr/bin/anydesk --tray"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=1).returncode==0
        except (OSError,subprocess.TimeoutExpired):
            active=False
        if not active:
            return
        button=Gtk.Button()
        button.set_size_request(42,42)
        button.set_halign(Gtk.Align.CENTER);button.set_valign(Gtk.Align.CENTER)
        button.get_style_context().add_class("enfoque-bg-icon")
        img=Gtk.Image.new_from_gicon(app.get_icon(),Gtk.IconSize.LARGE_TOOLBAR) if app.get_icon() else Gtk.Image.new_from_icon_name("application-x-executable",Gtk.IconSize.LARGE_TOOLBAR)
        img.set_pixel_size(24)
        button.set_image(img);button.set_tooltip_text("AnyDesk - abrir aplicativo")
        def launch(*_):
            self.window.hide()
            try: app.launch([],None)
            except GLib.Error: pass
        button.connect("clicked",launch)
        self.box.add(button);button.get_parent().show_all()
        self.legacy_shortcuts["anydesk"]=button

    def changed(self):
        n=len(self.items)+len(self.legacy_shortcuts)
        self.count.set_text(f"{n} aplicativo disponível" if n==1 else f"{n} aplicativos disponíveis")
        self.empty.set_no_show_all(bool(n));self.empty.set_visible(not bool(n))
        self.scroll.set_no_show_all(not bool(n));self.scroll.set_visible(bool(n))
        self.scroll.set_max_content_height(-1)
        self.scroll.set_min_content_height(50 if n<=4 else 98)
        self.scroll.set_max_content_height(50 if n<=4 else 98)
        if self.window.get_visible(): self.position()

    def position(self):
        if not self.window.get_visible(): return False
        screen=self.window.get_screen();sw,sh=screen.get_width(),screen.get_height()
        w,h=self.window.get_size()
        anchor=getattr(self.owner,"_background_anchor",sw-280)
        x=max(8,min(sw-w-8,anchor-w//2))
        y=max(8,sh-h-54)
        if tuple(self.window.get_position())!=(x,y): self.window.move(x,y)
        return False

    def prepare(self):
        self.install_legacy_shortcuts()
        self.changed()
        light=laptop_backlight()
        self.brightness_box.set_no_show_all(not bool(light))
        self.brightness_box.set_visible(bool(light))
        n=len(self.items)+len(self.legacy_shortcuts)
        height=(211 if light else 137)+(48 if n>4 else 0)
        sw,sh=self.window.get_screen().get_width(),self.window.get_screen().get_height()
        self.window.set_size_request(min(304,sw-22),min(height,sh-76))
        self.window.resize(min(304,sw-22),min(height,sh-76))
        if light:
            self.device=light[0]
            if not self.pending:
                self.scale.handler_block(self.scale_handler)
                self.scale.set_value(max(1,light[1]))
                self.scale.handler_unblock(self.scale_handler)
                self.level.set_text(f"{light[1]}%")
        self.error.set_visible(bool(self.error.get_text()))

    def brightness_changed(self,scale):
        if self.pending: GLib.source_remove(self.pending)
        value=round(scale.get_value());device=self.device
        self.level.set_text(f"{value}%")
        self.brightness_generation+=1
        generation=self.brightness_generation
        def report(text):
            if generation==self.brightness_generation:
                self.error.set_text(text);self.error.set_visible(bool(text))
                self.position()
        def apply():
            self.pending=None
            try:
                proc=Gio.Subprocess.new(["brightnessctl","--device",device,"set",f"{value}%"],
                    Gio.SubprocessFlags.STDOUT_SILENCE|Gio.SubprocessFlags.STDERR_SILENCE)
                def done(p,result):
                    try:
                        p.wait_check_finish(result);report("")
                    except GLib.Error: report("Sem permissão para ajustar o brilho nesta sessão.")
                proc.wait_check_async(None,done)
            except GLib.Error: report("Controle de brilho indisponível.")
            return False
        self.pending=GLib.timeout_add(120,apply)
