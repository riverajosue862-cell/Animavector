"""La ventana de verdad, manejada en Chrome sin interfaz (necesita `playwright` y Chrome; si faltan, se omite).

    py pruebas/probar_ventana.py
"""
import io
import sys
import threading
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import servidor  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402
from vectorizador import avance, coreografia  # noqa: E402

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None


def dibujo(color="#39d5d2") -> bytes:
    im = Image.new("RGB", (240, 200), "white")
    d = ImageDraw.Draw(im)
    d.ellipse([20, 20, 150, 150], fill=color)
    d.rectangle([110, 60, 220, 160], fill="#0a0e11")
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def png(nombre: str, color="#39d5d2") -> dict:
    return {"name": nombre, "mimeType": "image/png", "buffer": dibujo(color)}


def lento(*_a, **_k):
    """Un motor que tarda 30 s y avisa de su avance: solo termina a tiempo si alguien lo cancela."""
    for _ in avance.recorrer(range(600), "Trabajo de prueba"):
        time.sleep(0.05)
    raise ValueError("nadie lo canceló")


@unittest.skipUnless(sync_playwright, "falta playwright")
class Ventana(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw = sync_playwright().start()
        cls.addClassCleanup(cls.pw.stop)
        try:
            cls.chrome = cls.pw.chromium.launch(channel="chrome")
        except Exception:
            raise unittest.SkipTest("no se pudo abrir Chrome") from None
        cls.addClassCleanup(cls.chrome.close)
        cls.srv = servidor.Servidor(("127.0.0.1", 0), servidor.Manejador)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.addClassCleanup(cls.srv.server_close)
        cls.addClassCleanup(cls.srv.shutdown)
        cls.url = f"http://127.0.0.1:{cls.srv.server_address[1]}/"

    def setUp(self):
        self.errores = []
        self.contexto = self.chrome.new_context(viewport={"width": 1366, "height": 768})
        self.addCleanup(self.contexto.close)
        self.p = self.contexto.new_page()
        self.p.set_default_timeout(15000)
        self.p.on("pageerror", lambda e: self.errores.append(str(e)))
        self.p.on("console", lambda m: self.errores.append(m.text) if m.type == "error" else None)
        self.abrir()

    def abrir(self, seccion=""):
        self.p.goto(self.url + seccion)
        self.p.wait_for_selector("#version:not(:empty)")

    def tearDown(self):
        self.assertEqual(self.errores, [])

    def subir(self, *archivos):
        self.p.set_input_files("#archivo", list(archivos))
        self.p.wait_for_function("n => document.querySelectorAll('#lista .chip:is(.bien,.medio,.mal)').length >= 1", arg=0)

    def libre(self):
        limite = time.time() + 5
        while servidor._turnos._value < servidor.MAX_TRABAJOS and time.time() < limite:
            self.p.wait_for_timeout(50)
        self.assertEqual(servidor._turnos._value, servidor.MAX_TRABAJOS, "el servidor sigue trabajando")

    # ------------------------------------------------------------ vectorizar
    def test_vectoriza_y_descarga(self):
        self.subir(png("logo.png"))
        self.assertNotEqual(self.p.inner_text("#nPunt"), "—")
        with self.p.expect_download() as d:
            self.p.click(".descargas [data-fmt=svg]")
        self.assertEqual(d.value.suggested_filename, "logo.svg")

    def test_teclas_de_vectorizar(self):
        self.subir(png("logo.png"))
        for tecla, sel in (("c", "[data-v=cortina]"), ("e", "[data-v=error]"), ("l", "[data-v=lado]"),
                           ("b", "[data-h=borrar]"), ("r", "[data-h=recortar]"), ("Escape", "[data-h=mover]")):
            self.p.keyboard.press(tecla)
            self.assertEqual(self.p.get_attribute(sel, "aria-pressed"), "true", tecla)
        self.p.fill("#campos input[type=text] >> nth=0", "")
        self.p.keyboard.type("cbe")                              # escribir en un campo no dispara atajos
        self.assertEqual(self.p.get_attribute("[data-v=lado]", "aria-pressed"), "true")
        self.assertEqual(self.p.get_attribute("[data-h=mover]", "aria-pressed"), "true")

    def test_las_teclas_sueltas_se_pueden_apagar(self):
        self.p.keyboard.press("?")
        self.assertTrue(self.p.is_visible("#ayuda"))
        self.p.uncheck("#atajosLetras")
        self.p.keyboard.press("Escape")
        self.assertFalse(self.p.is_visible("#ayuda"))
        self.p.keyboard.press("c")
        self.assertEqual(self.p.get_attribute("[data-v=lado]", "aria-pressed"), "true")
        self.abrir()
        self.assertFalse(self.p.is_checked("#atajosLetras"))

    def test_lista_con_el_teclado(self):
        self.p.set_input_files("#archivo", [png("a.png"), png("b.png", "#cc2244")])
        self.p.wait_for_selector("#lista li >> nth=1")
        self.p.focus("#lista .sel .elegir")
        self.p.keyboard.press("ArrowDown")
        self.assertEqual(self.p.inner_text("#lista .sel .n"), "b.png")
        self.p.keyboard.press("Delete")
        self.assertEqual(self.p.locator("#lista li").count(), 1)
        self.assertEqual(self.p.evaluate("document.activeElement.className"), "elegir")

    def test_cancelar_corta_el_trabajo_en_el_servidor(self):
        self.p.set_input_files("#archivo", png("a.png"))
        self.p.wait_for_selector(".descargas [data-fmt=svg]:enabled")
        with mock.patch.object(servidor.motor, "vectorizar", lento):
            self.p.keyboard.press("Control+Enter")
            self.p.wait_for_selector("#ocupado .velo-num:has-text('de 600')")
            self.assertIn("Trabajo de prueba", self.p.inner_text("#ocupado"))
            self.p.keyboard.press("Escape")
            self.p.wait_for_selector("#ocupado", state="hidden")
            self.libre()
        self.assertTrue(self.p.is_enabled(".descargas [data-fmt=svg]"))     # lo anterior sigue valiendo

    def nombres(self):
        return self.p.locator("#lista .n").all_inner_texts()

    def test_supr_y_la_x_quitan_la_fila_con_el_foco(self):
        self.p.set_input_files("#archivo", [png(f"{x}.png") for x in "abcd"])
        self.p.wait_for_selector("#lista li >> nth=3")
        self.p.wait_for_selector("#ocupado", state="hidden")
        self.p.focus("#lista li:nth-child(3) .elegir")
        self.p.keyboard.down("Delete")
        self.p.keyboard.down("Delete")                           # tecla mantenida: solo cuenta la primera
        self.p.keyboard.up("Delete")
        self.assertEqual(self.nombres(), ["a.png", "b.png", "d.png"])
        self.p.focus("#lista li:nth-child(3) .x")
        self.p.click("#btnVectorizar", no_wait_after=True)
        self.p.focus("#lista li:nth-child(3) .x")
        self.p.wait_for_selector("#ocupado", state="hidden")     # al terminar se redibuja la lista
        self.assertEqual(self.p.evaluate("document.activeElement.title"), "Quitar d.png")

    def test_muchas_imagenes_no_agotan_las_conexiones(self):
        self.subir(png("0.png"))
        with mock.patch.object(servidor.motor, "vectorizar", lento):
            self.p.set_input_files("#archivo", [png(f"{i}.png") for i in range(1, 9)])
            self.p.wait_for_selector("#lista li >> nth=8")
            for i in range(2, 9):               # la novena ya empezó al soltarlas
                self.p.click(f"#lista li:nth-child({i}) .elegir")
            self.p.wait_for_selector("#ocupado:has-text('En la fila')")
            self.p.click("#lista li:nth-child(1) .elegir")
            with self.p.expect_download(timeout=5000):
                self.p.click(".descargas [data-fmt=svg]")
            while self.p.locator("#lista li").count():
                self.p.click("#lista .x >> nth=0")
            self.libre()

    def test_pasar_con_flechas_no_pide_cada_imagen(self):
        self.subir(png("0.png"))
        vistos = []

        def contar(*a, **k):
            vistos.append(1)
            return lento()
        with mock.patch.object(servidor.motor, "vectorizar", contar):
            self.p.set_input_files("#archivo", [png(f"{i}.png") for i in range(1, 6)])
            self.p.wait_for_selector("#lista li >> nth=5")
            self.p.wait_for_selector("#ocupado .velo-num:has-text('de 600')")
            self.p.keyboard.press("Escape")
            self.p.click("#lista li:nth-child(1) .elegir")
            for _ in range(4):
                self.p.keyboard.press("ArrowDown")
            self.p.wait_for_selector("#ocupado .velo-num:has-text('de 600')")
            self.p.keyboard.press("Escape")
            self.libre()
        self.assertEqual(len(vistos), 2)

    def test_cancelar_no_vuelve_a_arrancar(self):
        self.subir(png("a.png"))
        with mock.patch.object(servidor.motor, "vectorizar", lento):
            self.p.keyboard.press("Control+Enter")
            self.p.wait_for_selector("#ocupado .velo-num:has-text('de 600')")
            self.p.evaluate("document.querySelector('#campos input[type=range]').dispatchEvent(new Event('input', {bubbles: true}))")
            self.p.evaluate("document.querySelector('#campos input[type=range]').dispatchEvent(new Event('change', {bubbles: true}))")
            self.p.keyboard.press("Escape")
            self.p.wait_for_timeout(700)
            self.assertFalse(self.p.is_visible("#ocupado"))
            self.libre()

    def test_el_zoom_se_conserva_al_cambiar_de_seccion(self):
        self.subir(png("a.png"))
        for _ in range(3):
            self.p.keyboard.press("+")
        antes = self.p.evaluate("document.querySelector('#lOrig').style.transform")
        self.p.keyboard.press("Alt+2")
        self.p.keyboard.press("Alt+1")
        self.assertEqual(self.p.evaluate("document.querySelector('#lOrig').style.transform"), antes)

    def test_ventana_baja_y_angosta(self):
        self.p.set_viewport_size({"width": 861, "height": 600})
        self.subir(png("a.png"))
        self.assertGreater(self.p.locator("#vista").bounding_box()["height"], 130)
        pie = self.p.locator(".pie").bounding_box()
        self.assertLessEqual(pie["y"] + pie["height"], 601)

    # ------------------------------------------------------------ secciones
    def test_secciones_con_alt_y_con_la_direccion(self):
        for tecla, s in (("Alt+2", "estudio"), ("Alt+3", "personajes"), ("Alt+4", "pixel"), ("Alt+1", "vectorizar")):
            self.p.keyboard.press(tecla)
            self.p.wait_for_selector(f"#secciones a[href='#{s}'][aria-current=page]")
            self.assertEqual(self.p.locator("main > section:visible").get_attribute("id"), s)
        self.abrir("#personajes")
        self.p.wait_for_selector(".mov")

    def test_un_trabajo_oculto_se_anuncia_en_su_pestana(self):
        with mock.patch.object(servidor.motor, "vectorizar", lento):
            self.p.set_input_files("#archivo", png("a.png"))
            self.p.wait_for_selector("#ocupado.si")
            self.p.keyboard.press("Alt+2")
            self.p.wait_for_selector("#secciones a[href='#vectorizar'].trabajando")
            self.p.keyboard.press("Alt+1")
            self.p.wait_for_selector("section#vectorizar")          # la sección cambia un instante después: antes, Escape va a la otra
            self.p.keyboard.press("Escape")
            self.libre()
        self.assertEqual(self.p.inner_text("#lista .chip"), "cancelada")

    def test_estudio(self):
        self.p.keyboard.press("Alt+2")
        self.p.set_input_files("#pzArchivo", png("muñeco.png"))
        self.p.wait_for_selector("#pzVista img")
        self.p.keyboard.press("Control+Enter")
        self.p.click("#rigAnimBtn")
        self.p.wait_for_selector("#pzAnimRes img")
        self.p.click("#tresBtn")
        with self.p.expect_download() as d:
            self.p.click("#pz3dRes a")
        self.assertTrue(d.value.suggested_filename.endswith(".glb"))
        self.p.click("#estTabs [data-e=pixel]")
        self.p.set_input_files("#pxArchivo", png("sprite.png"))
        self.p.wait_for_selector("#pxVista img")
        self.p.keyboard.press("Control+Enter")
        self.p.wait_for_selector("#pxRes a")
        self.p.click("#estTabs [data-e=animar]")
        self.p.set_input_files("#anArchivos", [png("1.png"), png("2.png", "#cc2244")])
        self.p.wait_for_selector("#anVista img")
        self.p.keyboard.press("Control+Enter")
        self.p.wait_for_selector("#anRes a")

    # ------------------------------------------------------------ píxel
    def pixel(self):
        self.abrir("#pixel")
        self.p.wait_for_selector("#piFxNuevo option[value=contorno]", state="attached")
        self.p.wait_for_selector("#piTiempo .pi-celda")

    def trazo(self, *puntos, boton="left"):
        """Arrastra por píxeles del sprite."""
        x0, y0, z = self.p.evaluate("""async () => { const { P } = await import('/js/pixel.js'), r = document.querySelector('#piLienzo').getBoundingClientRect();
            return [r.left + P.px, r.top + P.py, P.zoom]; }""")
        xy = [(x0 + (x + .5) * z, y0 + (y + .5) * z) for x, y in puntos]
        self.p.mouse.move(*xy[0])
        self.p.mouse.down(button=boton)
        for q in xy[1:]:
            self.p.mouse.move(*q, steps=3)
        self.p.mouse.up(button=boton)

    def doc(self, que):
        """`que` = expresión de JS con P (estado del editor), d (documento) y celda (RGBA de la capa y el cuadro elegidos)."""
        return self.p.evaluate("async q => { const { P } = await import('/js/pixel.js'); return new Function('P', 'd', 'celda', `return ${q}`)"
                               "(P, P.doc, P.doc.cuadros[P.cuadro].celdas[P.capa]); }", que)

    def pintados(self):
        return self.doc("celda.filter((v, i) => i % 4 === 3 && v).length")

    def subir_pixel(self, nombre, im, **como):
        buf = io.BytesIO()
        im.save(buf, nombre.rsplit(".")[-1].upper(), **como)
        self.p.set_input_files("#piArchivo", {"name": nombre, "mimeType": f"image/{nombre.rsplit('.')[-1]}", "buffer": buf.getvalue()})

    def test_pixel_dibuja_deshace_y_exporta(self):
        self.pixel()
        self.trazo((2, 2), (9, 2))
        self.assertEqual(self.pintados(), 8)
        self.p.keyboard.press("Control+z")
        self.assertEqual(self.pintados(), 0)
        self.p.keyboard.press("Control+y")
        self.assertEqual(self.pintados(), 8)
        self.p.keyboard.press("r")
        self.trazo((4, 6), (13, 15))
        self.assertEqual(self.pintados(), 8 + 36)
        self.p.keyboard.press("g")
        self.trazo((8, 10))
        self.assertEqual(self.pintados(), 8 + 100)
        self.p.keyboard.press("m")
        self.trazo((4, 6), (13, 15))
        for t in ["ArrowUp"] * 5 + ["ArrowDown"] * 6:              # pasa por encima de la línea y al irse no se la lleva
            self.p.keyboard.press(t)
        self.assertEqual(self.pintados(), 108)
        self.p.keyboard.press("Control+c")
        self.p.keyboard.press("Delete")
        self.assertEqual(self.pintados(), 8)
        self.p.keyboard.press("Control+v")
        self.assertEqual(self.pintados(), 108)
        self.p.keyboard.press("Delete")
        self.p.keyboard.press("Escape")
        self.p.click("#piCuadroCopia")
        self.p.keyboard.press("e")
        self.trazo((2, 2), (5, 2))
        self.assertEqual(self.doc("d.cuadros.map(c => Object.values(c.celdas)[0].filter((v, i) => i % 4 === 3 && v).length)"), [8, 4])
        self.p.click("#piTabs [data-t=efectos]")
        self.p.select_option("#piFxNuevo", "contorno")
        self.p.click("#piTabs [data-t=exportar]")
        self.p.fill("#piNombre", "Raya")
        self.p.click("#piEtiquetaNueva")
        self.p.click("#piExportar")
        with self.p.expect_download() as d:
            self.p.click("#piRes a:has-text('ZIP')")
        z = zipfile.ZipFile(d.value.path())
        self.assertLessEqual({"Raya.png", "Raya.png.meta", "Raya.tres", "Raya.gif"}, set(z.namelist()))
        self.assertIn(b'&"animacion1"', z.read("Raya.tres"))
        con_contorno = Image.open(io.BytesIO(z.read("cuadros/Raya_00.png"))).convert("RGBA").getchannel("A")
        self.assertGreater(sum(con_contorno.histogram()[1:]), 8)

    def test_pixel_convierte_corta_y_anima(self):
        self.pixel()
        self.p.click("#piTabs [data-t=archivo]")
        im, cols = Image.new("RGBA", (12, 12)), [(20, 30, 40, 255), (240, 90, 60, 255), (57, 213, 210, 255)]
        for i in range(12):
            for j in range(12):
                im.putpixel((i, j), cols[(i * j + i + j * j) % 3])
        self.subir_pixel("ia.png", im.resize((768, 768), Image.NEAREST))
        self.p.wait_for_selector("#piCand button.activo")
        self.p.wait_for_function("document.querySelector('#piLugar').textContent.startsWith('12 × 12')")
        self.assertEqual(self.doc("[...celda]"), list(im.tobytes()))
        self.subir_pixel("hoja.png", im.resize((48, 16), Image.NEAREST))
        self.p.wait_for_function("document.querySelector('#piOrigenTxt').textContent.includes('48 × 16')")
        self.p.click("#piOrigen summary:has-text('hoja de sprites')")
        self.p.fill("#piCols", "3")
        self.p.click("#piCortar")
        self.assertEqual(self.doc("[d.w, d.h, d.cuadros.length]"), [16, 16, 3])
        cuadros = [Image.new("RGB", (20, 20), c) for c in ("red", "lime", "blue", "white")]
        self.subir_pixel("a.gif", cuadros[0], save_all=True, append_images=cuadros[1:], duration=80)
        self.p.wait_for_function("document.querySelectorAll('#piTiempo .pi-cuadro').length === 4")
        self.assertEqual(self.doc("d.cuadros.map(c => c.ms)"), [80] * 4)
        self.p.click("#piTocar")
        self.p.wait_for_function("document.querySelector('#piTiempo .pi-cuadro.activo').dataset.c === '2'")
        self.p.click("#piTocar")
        # el trabajo sigue ahí al volver a abrir la ventana
        self.p.wait_for_function("""(localStorage.getItem('pixel') || '').includes('"w":20')""")
        self.p.reload()
        self.p.wait_for_function("document.querySelectorAll('#piTiempo .pi-cuadro').length === 4")
        self.assertEqual(self.doc("d.w"), 20)

    def test_pixel_todos_los_efectos_en_el_panel(self):
        self.pixel()
        self.p.keyboard.press("o")
        self.p.check("#piLleno")
        self.trazo((8, 8), (20, 22))
        self.p.click("#piCuadroCopia")
        self.p.click("#piCuadroCopia")
        self.p.click("#piTabs [data-t=efectos]")
        ids = self.p.eval_on_selector_all("#piFxNuevo option", "os => os.map(o => o.value).filter(Boolean)")
        self.assertEqual(len(ids), 23)
        for i in ids:
            with self.subTest(i):
                self.p.select_option("#piFxNuevo", i)
                self.assertEqual(self.doc("d.capas[0].efectos.map(e => e.tipo)"), [i])
                antes = self.doc("d.capas[0].efectos[0].valores")
                r = self.p.locator("#piFx input[type=range]").first
                if r.count():
                    clave, v = r.get_attribute("data-ajuste"), r.input_value()
                    r.focus()
                    self.p.keyboard.press("ArrowLeft" if v == r.get_attribute("max") else "ArrowRight")
                    ahora = self.doc("d.capas[0].efectos[0].valores")
                    self.assertEqual([k for k in antes if antes[k] != ahora[k]], [clave])
                    self.assertEqual(self.p.evaluate("document.activeElement.dataset.ajuste"), clave)
                    self.assertEqual(self.p.input_value(f"#piFx input[type=number][data-ajuste={clave}]"), r.input_value())
                self.p.click("#piFx [data-a=quita]")
                self.assertEqual(self.doc("d.capas[0].efectos.length"), 0)

    def test_pixel_orden_rango_y_tipos_de_control(self):
        self.pixel()
        self.trazo((8, 8), (20, 8))
        self.p.click("#piCuadroCopia")
        self.p.click("#piTabs [data-t=efectos]")
        self.p.select_option("#piFxNuevo", "contorno")
        self.p.select_option("#piFxNuevo", "sombra")
        fx = lambda js: self.doc(f"d.capas[0].efectos{js}")
        self.p.click("#piFx [data-i='1'] [data-a=sube]")
        self.assertEqual(fx(".map(e => e.tipo)"), ["sombra", "contorno"])
        self.p.select_option("#piFx [data-i='1'] select", "dentro")
        self.p.check("#piFx [data-i='1'] [data-ajuste=esquinas]")
        self.p.fill("#piFx [data-i='1'] input[type=color]", "#ff0000")
        self.assertEqual(fx("[1].valores"), {"color": "#ff0000", "grosor": 1, "lado": "dentro", "esquinas": True})
        self.p.fill("#piFx [data-i='0'] input[type=number][data-ajuste=dx]", "999")           # se queda en el tope
        self.p.keyboard.press("Tab")
        self.assertEqual(fx("[0].valores.dx"), 32)
        self.p.fill("#piFx [data-i='0'] [data-campo=desde]", "2")
        self.p.keyboard.press("Tab")
        self.p.fill("#piFx [data-i='0'] [data-campo=hasta]", "1")                             # antes del primero: no se acepta
        self.p.keyboard.press("Tab")
        self.assertEqual(fx("[0].desde"), 1)
        self.assertIsNone(fx("[0].hasta"))
        self.p.uncheck("#piFx [data-i='0'] [data-campo=activo]")
        self.assertFalse(fx("[0].activo"))
        self.p.keyboard.press("Control+z")
        self.assertTrue(fx("[0].activo"))
        self.p.click("#piFijar")
        self.assertEqual(fx(".length"), 0)

    def test_personaje_se_edita_en_pixel(self):
        self.abrir("#personajes")
        self.p.click("#pjMovs .mov:not([disabled])")
        self.p.wait_for_selector("#pjPixel", timeout=60000)
        n = int(self.p.inner_text("#pjRes p").split()[0])
        self.p.click("#pjPixel")
        self.p.wait_for_selector("#pixel:not([hidden])")
        self.assertEqual(self.doc("[d.w, d.h, d.cuadros.length]"), [64, 64, n])
        self.assertGreater(self.pintados(), 200)

    # ------------------------------------------------------------ personajes
    def test_personaje_se_mueve_y_se_descarga(self):
        self.p.keyboard.press("Alt+3")
        self.p.click(".pj[data-id=robot]")
        self.p.select_option("#pjEscala", "0.25")
        self.p.click(".mov[data-m=correr]")
        self.p.wait_for_selector("#pjRes a")
        with self.p.expect_download() as d:
            self.p.click("#pjRes a >> text=ZIP completo")
        self.assertIn("robot_correr", d.value.suggested_filename)
        for v in ("gif8", "sheet", "gif"):
            self.p.click(f"#pjVistas [data-v={v}]")
            self.p.wait_for_function("() => { const i = document.querySelector('#pjEscenario img'); return i.complete && i.naturalWidth > 0; }")
        self.assertFalse(self.p.is_visible("#pjGenerar"))
        self.p.select_option("#pjAlto", "32")                       # otra opción: ese clip ya no es el que se ve
        self.assertTrue(self.p.is_visible("#pjGenerar"))
        self.assertEqual(self.p.locator("#pjRes a").count(), 0)
        self.p.select_option("#pjAlto", "64")                       # y al volver, no se genera otra vez
        self.assertEqual(self.p.locator("#pjRes a").count(), 7)

    def test_otro_movimiento_cancela_el_anterior(self):
        vistos, original = [], coreografia.generar

        def animar(acciones, **k):
            vistos.extend(acciones)
            return lento() if acciones == ["saltar"] else original(acciones, **k)
        self.p.keyboard.press("Alt+3")
        self.p.wait_for_selector(".mov")
        self.p.select_option("#pjEscala", "0.25")
        with mock.patch.object(coreografia, "generar", animar):
            self.p.click(".mov[data-m=saltar]")
            self.p.wait_for_selector("#pjOcupado .velo-num:has-text('de 600')")
            self.p.click(".mov[data-m=trotar]")
            self.p.wait_for_selector("#pjRes a")
            self.libre()
        self.assertEqual(vistos, ["saltar", "trotar"])
        self.assertIn("trotar", self.p.inner_text("#pjTitulo"))

    def test_sin_vista_de_espalda_no_se_ofrecen_los_giros(self):
        original = servidor.Manejador._json

        def sin_espalda(yo, codigo, datos):
            if isinstance(datos, dict) and "personajes" in datos:
                for p in datos["personajes"]:
                    p["tiene_espalda"] = p["id"] != "robot"
                datos["con_error"] = {"roto": "le falta <FICHA>"}
            return original(yo, codigo, datos)
        with mock.patch.object(servidor.Manejador, "_json", sin_espalda):
            self.p.keyboard.press("Alt+3")
            self.p.wait_for_selector(".mov")
        self.assertTrue(self.p.is_enabled(".mov[data-m=mov_spin]"))
        self.p.click(".pj[data-id=robot]")
        self.assertFalse(self.p.is_enabled(".mov[data-m=mov_spin]"))
        self.assertTrue(self.p.is_enabled(".mov[data-m=correr]"))
        self.assertIn("le falta <FICHA>", self.p.inner_text(".pj.roto"))

    def test_releer_rehace_el_clip_y_conserva_el_foco(self):
        self.p.keyboard.press("Alt+3")
        self.p.wait_for_selector(".mov")
        self.p.select_option("#pjEscala", "0.25")
        self.p.focus("#pjReleer")
        self.p.keyboard.press("Enter")
        self.p.evaluate("document.querySelector('.mov[data-m=trotar]').click()")      # antes de que llegue la lista
        self.p.wait_for_selector("#pjRes a")
        self.assertEqual(self.p.evaluate("document.activeElement.id"), "pjReleer")
        self.p.select_option("#pjAlto", "32")
        self.p.focus("#pjGenerar")
        self.p.keyboard.press("Enter")
        self.p.wait_for_selector("#pjRes a")
        self.assertEqual(self.p.evaluate("document.activeElement.dataset.m"), "trotar")

    def test_sin_personajes_no_se_puede_pedir_nada(self):
        self.p.keyboard.press("Alt+3")
        self.p.click(".mov[data-m=trotar]")
        self.p.wait_for_selector("#pjRes a")
        with mock.patch.object(servidor, "personajes_api", lambda: {"personajes": [], "con_error": {}, "movimientos": [
                {"nombre": "trotar", "titulo": "trotar", "categoria": "carrera", "duracion": 1, "bucle": True, "gira": False}], "interpolaciones": ["pchip"]}):
            self.p.click("#pjReleer")
            self.p.wait_for_selector("#pjPista:has-text('No hay personajes')")
        self.assertFalse(self.p.is_enabled(".mov[data-m=trotar]"))
        self.assertFalse(self.p.is_visible("#pjGenerar"))

    # ------------------------------------------------------------ accesibilidad
    def test_todo_control_tiene_nombre(self):
        self.subir(png("logo.png"))
        self.p.evaluate("location.hash = 'personajes'")
        self.p.wait_for_selector(".mov")
        sin = self.p.evaluate("""() => [...document.querySelectorAll('button, input, select, textarea, [tabindex="0"]')]
            .filter(e => e.type !== 'file' && !(e.getAttribute('aria-label') || e.labels?.length || e.textContent.trim() || e.title))
            .map(e => e.outerHTML.slice(0, 120))""")
        self.assertEqual(sin, [])
        repetidos = self.p.evaluate("""() => { const v = {}; document.querySelectorAll('[id]').forEach(e => v[e.id] = (v[e.id] || 0) + 1);
            return Object.keys(v).filter(k => v[k] > 1); }""")
        self.assertEqual(repetidos, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
