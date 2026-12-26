"""Personajes: medidas sacadas del rig, movimientos adaptados a otro cuerpo, revisión de fichas y carpetas separadas."""
from __future__ import annotations

import contextlib
import io
import json
import math
import os
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import cli
from vectorizador import animacion
from vectorizador import coreografia as co
from vectorizador import personajes as ps
from vectorizador import piezas as pz
from vectorizador import plantillas, sprites8bit

TODOS = [*co.MOVIMIENTOS, *co.SECUENCIAS]


def _hornear(quien, nombre):
    modelo, meta = co.construir(quien)
    sp = co.spec_de_accion(nombre)
    return modelo, meta, *co.hornear(modelo, meta, sp["claves"], sp["cuadros"], sp["fps"])


class PruebaMedidas(unittest.TestCase):
    def test_las_medidas_de_kitzu_salen_de_su_rig(self):
        modelo, meta = plantillas.construir_modelo("kitzu_ilustrado")
        m = ps.medir(modelo, meta)
        for c in ("eje_x", "suelo", "efector", "cadera_pierna", "brazo", "alturas", "cola_pivote_y"):
            self.assertEqual(m[c], getattr(ps.CANON, c), c)
        for c, tol in (("alcance", 0.2), ("cola_largo", 5), ("barbilla", 1), ("cabeza_ancho", 1), ("torso_ancho", 2)):
            self.assertAlmostEqual(m[c], getattr(co.KITZU, c), delta=tol, msg=c)

    def test_kitzu_no_pasa_por_la_adaptacion(self):
        s = {"cx": 1.0}
        self.assertTrue(ps.es_canon(co.KITZU))
        self.assertIs(ps.adaptar(s, co.KITZU), s)

    def test_el_robot_tiene_otro_cuerpo(self):
        self.assertFalse(ps.es_canon(co.PERSONAJES["robot"]))

    def test_la_formula_de_adaptar_no_mueve_un_cuerpo_igual(self):
        casi = replace(co.KITZU, suelo=co.KITZU.suelo + 1e-7)      # obliga a pasar por el cálculo
        self.assertFalse(ps.es_canon(casi))
        for nombre in ("lanzar", "celebrar", "mov_spin"):
            _, _, estados, _, _ = _hornear("kitzu", nombre)
            for s in estados:
                n = ps.adaptar(s, casi)
                for c in ("cx", "cy", "pix_i", "pix_d", "alt_i", "alt_d", "bi", "abi", "bd", "abd"):
                    self.assertAlmostEqual(n[c], s[c], delta=0.05, msg=f"{nombre}: {c}")


class PruebaRobot(unittest.TestCase):
    def test_dibujo_sin_recortes_y_pies_firmes(self):
        pj = co.PERSONAJES["robot"]
        w, h = pj.lienzo[0] // 4, pj.lienzo[1] // 4
        for nombre in co.MOVIMIENTOS:
            with self.subTest(nombre):
                modelo, _, estados, poses, infos = _hornear("robot", nombre)
                imgs = [co._png_a_img(animacion._render_svg_png(pz.svg_frame(modelo, p), w, h)) for p in poses]
                v = co.validar(modelo, estados, poses, infos, imgs, pj)
                self.assertEqual(v["cuadros_recortados_por_el_lienzo"], [])
                self.assertLess(v["pies_plantados_deslizamiento_max_px_entre_cuadros"], 1)
                self.assertLess(v["cadera_bajada_automatica_max_px"], 20)        # más es un split

    def test_toda_la_biblioteca_llega_al_piso_con_matrices_validas(self):
        pj = co.PERSONAJES["robot"]
        for nombre in TODOS:
            with self.subTest(nombre):
                modelo, meta, estados, poses, infos = _hornear("robot", nombre)
                for prev, s, pose, info in zip([None, *infos], estados, poses, infos):
                    mats = pz._matrices_mundo(modelo, pose)
                    for lado in ("izq", "der"):
                        x, y = co._punto(mats, f"pierna-{lado}", pj.efector[lado])
                        ox, oy, alt = info["objetivos"][lado]
                        if alt < ps.apoyo(pj):
                            self.assertLess(math.hypot(x - ox, y - oy), 1.5)
                    for pid, m in mats.items():
                        self.assertTrue(all(math.isfinite(v) for v in m), pid)

    def test_un_pie_quieto_en_kitzu_sigue_quieto_en_el_robot(self):
        for nombre in ("mov_dip", "lanzar", "correr"):
            _, _, estados, _, _ = _hornear("kitzu", nombre)
            robot = [ps.adaptar(s, co.PERSONAJES["robot"]) for s in estados]
            for a, b, ra, rb in zip(estados, estados[1:], robot, robot[1:]):
                for x in "id":
                    if abs((a["cx"] + a[f"pix_{x}"]) - (b["cx"] + b[f"pix_{x}"])) < 1e-9:
                        self.assertAlmostEqual(ra["cx"] + ra[f"pix_{x}"], rb["cx"] + rb[f"pix_{x}"], places=6)

    def test_las_manos_se_juntan_en_el_pecho_del_robot(self):
        modelo, meta, _, poses, _ = _hornear("robot", "atrapar")
        a = pz.anclas_mundo(modelo, poses[0])
        pecho, izq, der = a["pecho"], a["mano_izq"], a["mano_der"]
        self.assertLess(math.dist(izq, der), 60)
        self.assertLess(math.dist(((izq[0] + der[0]) / 2, (izq[1] + der[1]) / 2), pecho), 60)

    def test_los_brazos_giran_hacia_donde_giran_los_de_kitzu(self):
        robot = co.PERSONAJES["robot"]
        cortos = replace(robot, brazo={"izq": ((158, 300), (150, 322), (146, 344)), "der": ((362, 300), (370, 322), (374, 344))})
        cabezon = replace(robot, alturas=(62.0, 340.0, 341.0, 356.0, 456.0))
        for nombre in ("atrapar", "lanzar", "celebrar", "mov_spin", "jump_ball"):
            pk = _hornear("kitzu", nombre)[3]
            for quien in (robot, cortos, cabezon):
                pr = _hornear(quien, nombre)[3]
                for pid in ("brazo-izq", "brazo-der", "antebrazo-izq", "antebrazo-der"):
                    for k0, k1, r0, r1 in zip(pk, pk[1:], pr, pr[1:]):
                        dif = (r1[pid]["rot"] - r0[pid]["rot"]) - (k1[pid]["rot"] - k0[pid]["rot"])
                        self.assertLessEqual(abs(dif), 180.001, f"{nombre} {pid}")

    def test_pies_se_levantan_segun_la_pierna(self):
        robot = co.PERSONAJES["robot"]
        s = max(_hornear("kitzu", "saltar")[4], key=lambda i: i["objetivos"]["izq"][2])["objetivos"]["izq"][2]
        r = max(_hornear("robot", "saltar")[4], key=lambda i: i["objetivos"]["izq"][2])["objetivos"]["izq"][2]
        self.assertGreater(s, 50)
        self.assertAlmostEqual(r, s * robot.alcance / ps.CANON.alcance, places=6)

    def test_brazo_extendido_conserva_direccion_y_estiramiento(self):
        robot = co.PERSONAJES["robot"]

        def alcance(brazo, r1, r2):
            h, c, m = brazo
            a = math.atan2(c[1] - h[1], c[0] - h[0]) + math.radians(r1)
            b = math.atan2(m[1] - c[1], m[0] - c[0]) + math.radians(r1 + r2)
            l1, l2 = math.dist(h, c), math.dist(c, m)
            x, y = l1 * math.cos(a) + l2 * math.cos(b), l1 * math.sin(a) + l2 * math.sin(b)
            return math.degrees(math.atan2(y, x)), math.hypot(x, y) / (l1 + l2)

        for giro in (0.0, -40.0, -78.0, -120.0, -150.0):         # del brazo caído al brazo en alto
            recto = {**co.ESTADO_BASE, "t": 0.0, "bd": giro, "abd": 0.0}
            n = ps.adaptar(recto, robot)
            dk, ek = alcance(ps.CANON.brazo["der"], giro, 0.0)
            dr, er = alcance(robot.brazo["der"], n["bd"], n["abd"])
            self.assertAlmostEqual(math.remainder(dr - dk, 360), 0, delta=1, msg=giro)
            self.assertAlmostEqual(er, ek, delta=0.01, msg=giro)

    def test_de_espalda_el_torso_tapa_el_balon_del_pecho(self):
        modelo, _, _, poses, infos = _hornear("robot", "mov_spin")
        tapados = [p for p, i in zip(poses, infos) if i["espalda"]
                   and not p["balon-izq"]["visible"] and not p["balon-der"]["visible"]]
        self.assertTrue(tapados)
        self.assertTrue(all(min(p[f"mano-{x}"]["z"] for x in ("izq", "der")) < modelo.por_id("torso").z for p in tapados))

    def test_de_espalda_usa_su_dibujo(self):
        modelo, _, _, poses, infos = _hornear("robot", "mov_spin")
        i = next(i for i, x in enumerate(infos) if x["espalda"])
        self.assertEqual(poses[i]["torso"]["variante"], "espalda")
        self.assertIn(modelo.por_id("cabeza").variantes_svg["espalda"], pz.svg_frame(modelo, poses[i]))


class PruebaRevisar(unittest.TestCase):
    def setUp(self):
        self.modelo, self.meta = plantillas.construir_modelo("robot_ejemplo")

    def _faltas(self):
        return " | ".join(ps.revisar(self.modelo, self.meta)["faltas"])

    def _avisos(self):
        return " | ".join(ps.revisar(self.modelo, self.meta)["avisos"])

    def test_los_dos_personajes_estan_completos(self):
        self.assertEqual(co.PERSONAJES_CON_ERROR, {})
        for quien in ("kitzu", "robot"):
            self.assertEqual(ps.revisar_plantilla(quien)["faltas"], [])
        self.assertEqual(ps.revisar_plantilla("kitzu")["avisos"], [])

    def test_nombra_las_piezas_que_faltan(self):
        self.modelo.piezas = [p for p in self.modelo.piezas if p.id not in ("mano-izq", "pierna-der")]
        self.assertIn("mano-izq", self._faltas())
        self.assertIn("pierna-der", self._faltas())

    def test_pieza_mal_colgada_y_expresion_sin_dibujo(self):
        self.modelo.por_id("mano-izq").padre = "torso"
        self.assertIn("mano-izq debe colgar de antebrazo-izq", self._faltas())
        self.modelo.por_id("mano-izq").padre = "antebrazo-izq"
        self.meta["expresiones"] = {**self.meta["expresiones"], "seria": {"boca": {"variante": "rara"}}}
        self.assertIn("boca/rara", self._faltas())

    def test_medida_mal_escrita_y_lados_cambiados(self):
        self.meta["ficha"] = {"id": "x", "medidas": {"suelos": 3}}
        self.assertIn("suelos", self._faltas())
        self.meta["ficha"] = {"id": "x"}
        i, d = self.modelo.por_id("brazo-izq"), self.modelo.por_id("brazo-der")
        i.pivote, d.pivote = d.pivote, i.pivote
        self.assertIn("hombros", self._faltas())

    def test_sin_espalda_ni_expresiones_solo_avisa(self):
        self.meta["vista_espalda"], self.meta["expresiones"] = {}, {}
        self.assertEqual(self._faltas(), "")
        self.assertIn("espalda", self._avisos())
        self.assertIn("expresiones", self._avisos())

    def test_medidas_con_forma_incorrecta(self):
        for medidas in ({"alturas": (62, 204, 300, 356)}, {"suelo": "590"}, {"brazo": {"izq": (1, 2)}}, {"lienzo": (0, 5)}):
            self.meta["ficha"] = {"id": "x", "medidas": medidas}
            self.assertIn(next(iter(medidas)), self._faltas())

    def test_reglas_del_cuerpo(self):
        self.meta["ficha"] = {"id": "x", "medidas": {"alcance": 60.0}}
        self.assertIn("no alcanza el suelo", self._faltas())
        self.meta["ficha"] = {"id": "x", "medidas": {"alturas": (62, 204, 356, 300, 456)}}
        self.assertIn("de arriba abajo", self._faltas())
        self.meta["ficha"] = {"id": "x"}
        self.modelo.por_id("brazo-izq").pivote[0] += 10
        self.assertIn("hombros no simétricos", self._avisos())
        cola = replace(self.modelo.por_id("boca"), id="colas", padre="torso")
        self.modelo.piezas.append(cola)
        self.assertIn("colas debe ser raíz", self._faltas())

    def test_una_pieza_muy_salida_agranda_el_lienzo(self):
        self.modelo.piezas.append(replace(self.modelo.por_id("boca"), id="colas", padre=None, bbox=[260, 380, 630, 90]))
        m = ps.medir(self.modelo, self.meta)
        self.assertGreater(m["lienzo"][0], m["off"][0] + 890)

    def test_piernas_diminutas_avisa(self):
        with tempfile.TemporaryDirectory() as t:
            ruta = Path(t) / "paticorto.py"
            fuente = (ROOT / "plantillas" / "robot_ejemplo.py").read_text(encoding="utf-8")
            nueva = fuente.replace('"cadera": (212, 462), "rodilla": (206, 522)',
                                   '"cadera": (190, 462), "rodilla": (170, 492)').replace('"tobillo": (206, 578)', '"tobillo": (150, 520)')
            self.assertNotEqual(fuente, nueva)
            ruta.write_text(nueva, encoding="utf-8")
            r = ps.revisar_plantilla(ruta)
        self.assertEqual(r["faltas"], [])
        self.assertIn("piernas muy cortas", " ".join(r["avisos"]))

    def test_ids_repetidos_o_invalidos(self):
        robot = (ROOT / "plantillas" / "robot_ejemplo.py").read_text(encoding="utf-8")
        with tempfile.TemporaryDirectory() as t, mock.patch.object(plantillas, "DIR_PLANTILLAS", Path(t)):
            for n in ("kitzu_ilustrado", "kitzu_ilustrado - copia"):          # la copia va antes en orden alfabético
                (Path(t) / f"{n}.py").write_bytes((ROOT / "plantillas" / "kitzu_ilustrado.py").read_bytes())
            for n in ("dragon", "robot_ejemplo"):
                (Path(t) / f"{n}.py").write_text(robot, encoding="utf-8")
            (Path(t) / "fuera.py").write_text(robot.replace('"id": "robot"', '"id": "../fuera"'), encoding="utf-8")
            (Path(t) / "sale.py").write_text("import sys\nsys.exit(0)\n", encoding="utf-8")
            buenos, errores = ps.disponibles()
            self.assertEqual({k: v.plantilla for k, v in buenos.items()}, {"kitzu": "kitzu_ilustrado"})
            self.assertEqual(set(errores), {"kitzu_ilustrado - copia", "dragon", "robot_ejemplo", "fuera", "sale"})
            self.assertIn("también es de robot_ejemplo", " ".join(ps.revisar_plantilla("dragon")["faltas"]))
            self.assertIn("inválido", " ".join(ps.revisar_plantilla("fuera")["faltas"]))

    def test_plantilla_json_con_vista_de_espalda(self):
        with tempfile.TemporaryDirectory() as t:
            ruta = Path(t) / "robot.json"
            ruta.write_text(json.dumps({"ficha": {"id": "rj"}, "rig": self.modelo.rig(), "expresiones": self.meta["expresiones"],
                                        "vista_espalda": self.meta["vista_espalda"]}), encoding="utf-8")
            self.assertNotIn("espalda", " ".join(ps.revisar_plantilla(ruta)["avisos"]))
            self.assertTrue(co.construir(co.buscar_personaje(str(ruta)))[1]["tiene_espalda"])

    def test_plantilla_rota_no_impide_usar_las_demas(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(plantillas, "DIR_PLANTILLAS", Path(t)):
            for n in ("kitzu_ilustrado", "robot_ejemplo"):
                (Path(t) / f"{n}.py").write_bytes((ROOT / "plantillas" / f"{n}.py").read_bytes())
            (Path(t) / "rota.py").write_text("FICHA = {'id': 'rota'}\nraise RuntimeError('ups')\n", encoding="utf-8")
            buenos, errores = ps.disponibles()
            self.assertEqual(list(buenos), ["kitzu", "robot"])
            self.assertIn("ups", errores["rota"])
            self.assertIn("ups", ps.revisar_plantilla("rota")["faltas"][0])


class PruebaGenerar(unittest.TestCase):
    RAPIDO = {"escala": 0.2, "con_8bit": False}

    def test_cada_personaje_en_su_carpeta(self):
        # sin procesos auxiliares: heredarían la carpeta temporal y Windows no dejaría borrarla
        with mock.patch.dict(os.environ, ANIMAVECTOR_PROCESOS="1"), tempfile.TemporaryDirectory() as t, contextlib.chdir(t):
            r = co.generar(["reposo"], personaje="robot", **self.RAPIDO)
            self.assertEqual(Path(r["salida"]), Path("salida/movimientos/robot"))
            anim = json.loads((Path(r["salida"]) / "reposo" / "anim.json").read_text(encoding="utf-8"))
            self.assertEqual(anim["personaje"], "robot_ejemplo")
            self.assertTrue((Path(r["salida"]) / "reposo" / anim["rig"]).resolve().is_file())
            antes = Path(r["indice"]).read_bytes()
            with self.assertRaisesRegex(ValueError, "ya guarda las animaciones de Tuerca"):
                co.generar(["reposo"], personaje="kitzu", salida=r["salida"], **self.RAPIDO)
            self.assertEqual(Path(r["indice"]).read_bytes(), antes)
            self.assertFalse((Path(r["salida"]) / "kitzu_rig.json").exists())

    def test_sin_vista_de_espalda_rechaza_solo_los_giros(self):
        with tempfile.TemporaryDirectory() as t:
            fuente = (ROOT / "plantillas" / "robot_ejemplo.py").read_text(encoding="utf-8")
            ruta = Path(t) / "plano.py"
            ruta.write_text(fuente.replace("def vista_espalda(", "def _sin_uso("), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "no tiene vista de espalda"):
                co.generar(["mov_spin"], personaje=str(ruta), salida=Path(t) / "a", **self.RAPIDO)
            self.assertFalse((Path(t) / "a").exists())
            r = co.generar(["mov_spin", "reposo"], personaje=str(ruta), salida=Path(t) / "b", **self.RAPIDO)
            self.assertEqual((r["omitidos"], [m["nombre"] for m in r["movimientos"]]), (["mov_spin"], ["reposo"]))
            self.assertIn("mov_spin", r["avisos"][0])

    def test_un_corte_a_medio_lote_conserva_el_indice(self):
        bien = {"nombre": "reposo"}
        with tempfile.TemporaryDirectory() as t, \
                mock.patch.object(co, "exportar_clip", side_effect=[bien, RuntimeError("corte")]):
            with self.assertRaises(RuntimeError):
                co.generar(["reposo", "saltar"], personaje="robot", salida=t)
            indice = json.loads((Path(t) / "indice.json").read_text(encoding="utf-8"))
        self.assertEqual((indice["id"], [m["nombre"] for m in indice["movimientos"]]), ("robot", ["reposo"]))

    def test_no_pisa_la_carpeta_versionada_de_kitzu(self):
        with tempfile.TemporaryDirectory() as t:
            datos = (ROOT / "animaciones" / "kitzu" / "indice.json").read_bytes()
            (Path(t) / "indice.json").write_bytes(datos)
            with self.assertRaisesRegex(ValueError, "ya guarda las animaciones de Kitzu"):
                co.generar(["reposo"], personaje="robot", salida=t, **self.RAPIDO)
            self.assertEqual((Path(t) / "indice.json").read_bytes(), datos)

    def test_un_rig_exportado_conserva_numero_y_colores(self):
        with tempfile.TemporaryDirectory() as t:
            for plantilla, paleta in (("kitzu_ilustrado", "wf"), ("robot_ejemplo", "plantilla")):
                modelo, _ = plantillas.construir_modelo(plantilla)
                ruta = Path(t) / f"{plantilla}_rig.json"
                ruta.write_text(modelo.rig_json(), encoding="utf-8")
                self.assertEqual(sprites8bit.paleta_de_plantilla(str(ruta)), paleta)
                self.assertEqual(sprites8bit.plantilla_a_8bit(str(ruta), paleta_8bit=paleta)["png"],
                                 sprites8bit.plantilla_a_8bit(plantilla, paleta_8bit=paleta)["png"])

    def test_anim_json_reusado_como_claves_conserva_la_interpolacion(self):
        sp = co.spec_desde_json(ROOT / "animaciones" / "kitzu" / "mov_dip" / "anim.json")
        self.assertEqual(sp["interpolacion"], "pchip")

    def test_ocho_bits_con_los_colores_del_robot(self):
        self.assertEqual(sprites8bit.paleta_de_plantilla("kitzu_ilustrado"), "wf")
        self.assertEqual(sprites8bit.paleta_de_plantilla("robot_ejemplo"), "plantilla")
        sp = sprites8bit.plantilla_a_8bit("robot_ejemplo", paleta_8bit=sprites8bit.paleta_de_plantilla("robot_ejemplo"))
        self.assertIn("#E8A33D", [c.upper() for c in sp["paleta"]])
        x, _, lado, _ = co.caja_8bit(co.PERSONAJES["robot"])
        self.assertLessEqual(x, 0)
        self.assertGreaterEqual(x + lado, co.PERSONAJES["robot"].lienzo[0])


class PruebaCli(unittest.TestCase):
    def _cli(self, *args):
        with contextlib.redirect_stdout(io.StringIO()) as s:
            codigo = cli.main([*args, "--json"])
        return codigo, json.loads(s.getvalue())

    def test_listar_y_revisar(self):
        codigo, r = self._cli("personaje")
        self.assertEqual((codigo, [p["id"] for p in r["personajes"]]), (0, [
            "kitzu", "robot"]))
        codigo, r = self._cli("personaje", "--revisar", "robot")
        self.assertEqual((codigo, r["listo"]), (0, True))

    def test_revisar_uno_incompleto_termina_con_error(self):
        with tempfile.TemporaryDirectory() as t:
            ruta = Path(t) / "sin_ficha.py"
            ruta.write_text((ROOT / "plantillas" / "robot_ejemplo.py").read_text(encoding="utf-8")
                            .replace("FICHA = {", "OTRA = {"), encoding="utf-8")
            codigo, r = self._cli("personaje", "--revisar", str(ruta))
        self.assertNotEqual(codigo, 0)
        self.assertIn("FICHA", r["faltas"][0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
