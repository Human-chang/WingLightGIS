"""第 5 步第二段：向量與 CAD 分頁改走 run_task、來源座標系選單、DXF 點線面分層卡片的測試。"""

from __future__ import annotations

import json
import time
import unittest
from pathlib import Path
from unittest import mock

from core import geo_io
from core.env_runner import run_command
from tests._support import SAMPLE_KML_LAYERS, IsolatedWorkspaceTestCase, convert_vector, line, square, write_geojson, write_kml

TWD67_LABEL = "TWD67 121 分帶 (七參數轉換，臺灣本島)"


class TestVectorTab(IsolatedWorkspaceTestCase):
    def setUp(self) -> None:
        super().setUp()
        import ui.dashboard_app as dash

        self.app = dash.GisMasterToolkitApp(start_tool="dem")
        self.inspector = self.app.inspector_panel
        self.tab = self.app.tab_vector
        self.app.update()

    def tearDown(self) -> None:
        self.app.destroy()
        super().tearDown()

    def _pump_until_idle(self, timeout: float = 120.0) -> None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            self.app.update()
            if not self.inspector.is_busy:
                self.app.update()
                return
            time.sleep(0.02)
        self.fail("背景作業逾時未結束")

    def _log_text(self) -> str:
        return self.inspector.txt_terminal.get("1.0", "end")

    def _write_dxf(self) -> Path:
        source = self.data_dir / "mixed.geojson"
        features = [
            ({"Layer": "P"}, {"type": "Point", "coordinates": [250010.0, 2650010.0, 12.5]}),
            ({"Layer": "P"}, {"type": "Point", "coordinates": [250020.0, 2650020.0, 13.5]}),
            ({"Layer": "L"}, {"type": "LineString", "coordinates": [[250000.0, 2650000.0, 10.0], [250100.0, 2650050.0, 20.0]]}),
            ({"Layer": "B"}, square(250030, 2650030, 250060, 2650050)),
        ]
        collection = {
            "type": "FeatureCollection",
            "features": [{"type": "Feature", "properties": props, "geometry": geom} for props, geom in features],
        }
        source.write_text(json.dumps(collection, ensure_ascii=False), encoding="utf-8")
        target = self.data_dir / "mixed.dxf"
        run_command(["ogr2ogr", "-f", "DXF", str(target), str(source)])
        return target

    def test_dxf_split_card_end_to_end(self) -> None:
        dxf = self._write_dxf()
        self.tab._set_entry(self.tab.entry_dxf_split_file, str(dxf))
        with mock.patch("ui.lab.tab_vector_cad.messagebox") as tab_box, mock.patch("ui.panel_inspector.messagebox") as box:
            self.tab._handle_split_dxf_by_geometry()
            self._pump_until_idle()
            box.showerror.assert_not_called()
            tab_box.showinfo.assert_called_once()
            message = tab_box.showinfo.call_args[0][1]

        out_gpkg = dxf.parent / "mixed_layers.gpkg"
        self.assertTrue(out_gpkg.exists(), "成果應寫在 DXF 同資料夾")
        self.assertEqual(geo_io.read_layer_info(out_gpkg, "points").feature_count, 2)
        self.assertEqual(geo_io.read_layer_info(out_gpkg, "lines").feature_count, 1)
        self.assertEqual(geo_io.read_layer_info(out_gpkg, "polygons").feature_count, 1)
        self.assertIn("點 2 個", message)
        self.assertIn("線 1 個", message)
        self.assertIn("面 1 個", message)
        self.assertIn("[DXF 分層完成]", self._log_text())

    def test_dxf_split_card_rejects_dwg(self) -> None:
        self.tab._set_entry(self.tab.entry_dxf_split_file, str(self.data_dir / "plan.dwg"))
        with mock.patch("ui.lab.tab_vector_cad.messagebox") as tab_box:
            self.tab._handle_split_dxf_by_geometry()
            tab_box.showwarning.assert_called_once()
            self.assertIn("DXF", tab_box.showwarning.call_args[0][1])
        self.assertFalse(self.inspector.is_busy)

    def test_cadastral_intersection_accepts_gpkg_end_to_end(self) -> None:
        boundary = write_geojson(self.data_dir / "boundary.geojson", [({"name": "site"}, square(250050, 2650000, 250150, 2650100))])
        parcels_src = write_geojson(
            self.data_dir / "parcels.geojson",
            [
                ({"段名": "大安段", "地號": "1"}, square(250000, 2650000, 250100, 2650100)),
                ({"段名": "信義段", "地號": "2"}, square(250100, 2650000, 250200, 2650100)),
            ],
        )
        parcels = convert_vector(parcels_src, self.data_dir / "parcels.gpkg")
        self.tab._set_entry(self.tab.entry_inter_bound, str(boundary))
        self.tab._set_entry(self.tab.entry_inter_cad, str(parcels))
        with mock.patch("ui.lab.tab_vector_cad.messagebox") as tab_box, mock.patch("ui.panel_inspector.messagebox") as box:
            self.tab._handle_run_cadastral_intersection()
            self._pump_until_idle()
            box.showerror.assert_not_called()
            tab_box.showinfo.assert_called_once()
            self.assertIn("劃入地號數: 2 筆", tab_box.showinfo.call_args[0][1])
        self.assertIn("[交集完成]", self._log_text())

    def _load_inter_boundary(self, path: Path) -> None:
        self.tab._load_inter_boundary(path)
        deadline = time.monotonic() + 60.0
        while self.tab._inter_layers_pending and time.monotonic() < deadline:
            self.app.update()
            time.sleep(0.02)
        self.app.update()

    def _run_cadastral_with_mock_engine(self) -> mock.Mock:
        """按「執行」(引擎換成假的)，回傳假引擎 (看傳下去的參數)。"""
        fake = mock.Mock(total_parcels_count=1, total_clipped_area_m2=1.0, total_clipped_area_ha=0.0001, excel_report_path=Path("r.xlsx"))
        with mock.patch("ui.lab.tab_vector_cad.messagebox"), mock.patch("ui.panel_inspector.messagebox") as box, mock.patch(
            "ui.lab.tab_vector_cad.generate_cadastral_intersection_report", return_value=fake
        ) as engine:
            self.tab._handle_run_cadastral_intersection()
            self._pump_until_idle()
            box.showerror.assert_not_called()
        return engine

    def test_cadastral_boundary_layer_menu_for_dxf_and_kml(self) -> None:
        """10-2：邊界是 DXF 或有好幾個圖層的 KML 時出現「邊界圖層」選單，選的圖層傳到交集；只有一個圖層的檔不出現。"""
        from ui.lab.tab_vector_cad import AUTO_BOUNDARY_LAYER_TEXT

        menu = self.tab.opt_inter_layer
        self.assertEqual(menu.winfo_manager(), "", "還沒選邊界檔時不顯示")
        self.tab._set_entry(self.tab.entry_inter_cad, str(self.data_dir / "parcels.shp"))

        x0, y0, x1, y1 = 250000.0, 2650000.0, 250100.0, 2650100.0
        ring = [line((x0, y0), (x1, y0)), line((x1, y0), (x1, y1)), line((x1, y1), (x0, y1)), line((x0, y1), (x0, y0))]
        source = write_geojson(
            self.data_dir / "site.geojson",
            [({"Layer": "SITE"}, geom) for geom in ring] + [({"Layer": "NOISE"}, line((x0, y0), (x1, y1)))],
        )
        dxf = self.data_dir / "site.dxf"
        run_command(["ogr2ogr", "-f", "DXF", str(dxf), str(source)])
        self._load_inter_boundary(dxf)
        self.assertEqual(menu.winfo_manager(), "grid")
        self.assertEqual(menu.cget("values"), ["NOISE", "SITE"])
        self.assertEqual(menu.get(), "NOISE", "DXF 預設第一個 CAD 圖層 (同裁切工具)")
        menu.set("SITE")
        self.assertEqual(self._run_cadastral_with_mock_engine().call_args[1]["boundary_layer"], "SITE")

        kml = write_kml(self.data_dir / "範圍.kml")
        self._load_inter_boundary(kml)
        self.assertEqual(menu.cget("values"), [AUTO_BOUNDARY_LAYER_TEXT, *SAMPLE_KML_LAYERS])
        self.assertEqual(menu.get(), AUTO_BOUNDARY_LAYER_TEXT)
        self.assertIsNone(self._run_cadastral_with_mock_engine().call_args[1]["boundary_layer"], "自動 = 交給程式挑")
        menu.set("工區範圍")
        self.assertEqual(self._run_cadastral_with_mock_engine().call_args[1]["boundary_layer"], "工區範圍")

        # 路徑改成手打的別的檔：選單列的不是這個檔的圖層，不傳圖層
        self.tab._set_entry(self.tab.entry_inter_bound, str(self.data_dir / "別的範圍.kml"))
        self.assertIsNone(self._run_cadastral_with_mock_engine().call_args[1]["boundary_layer"])

        shp = convert_vector(write_geojson(self.data_dir / "b.geojson", [({"n": 1}, square(x0, y0, x1, y1))]), self.data_dir / "b.shp")
        self._load_inter_boundary(shp)
        self.assertEqual(menu.winfo_manager(), "", "只有一個圖層的檔不顯示")
        self.assertIsNone(self._run_cadastral_with_mock_engine().call_args[1]["boundary_layer"])

    def test_merge_needs_two_files_and_writes_beside_first_input(self) -> None:
        first = write_geojson(self.data_dir / "a.geojson", [({"n": 1}, square(250000, 2650000, 250100, 2650100))])
        second = write_geojson(self.data_dir / "b.geojson", [({"n": 2}, square(250100, 2650000, 250200, 2650100))])

        self.tab.merge_files = [first.resolve()]
        with mock.patch("ui.lab.tab_vector_cad.messagebox") as tab_box:
            self.tab._handle_run_merge_vectors()
            tab_box.showwarning.assert_called_once()
        self.assertFalse(self.inspector.is_busy)

        self.tab.merge_files = [first.resolve(), second.resolve()]
        with mock.patch("ui.lab.tab_vector_cad.messagebox") as tab_box, mock.patch("ui.panel_inspector.messagebox") as box:
            self.tab._handle_run_merge_vectors()
            self._pump_until_idle()
            box.showerror.assert_not_called()
            tab_box.showinfo.assert_called_once()
        merged = self.data_dir / "merged_layers.gpkg"
        self.assertTrue(merged.exists(), "合併成果應寫在第一個來源檔的資料夾，而不是暫存目錄")
        self.assertEqual(geo_io.read_layer_info(merged).feature_count, 2)

    def test_selected_source_srs_reaches_every_engine(self) -> None:
        self.tab.opt_source_srs.set(TWD67_LABEL)
        shp = str(self.data_dir / "x.shp")
        self.tab._set_entry(self.tab.entry_simp_file, shp)
        self.tab._set_entry(self.tab.entry_csv_file, str(self.data_dir / "pts.csv"))
        self.tab._set_entry(self.tab.entry_split_file, shp)
        self.tab._set_entry(self.tab.entry_split_col, "SECT")
        self.tab._set_entry(self.tab.entry_inter_bound, shp)
        self.tab._set_entry(self.tab.entry_inter_cad, shp)
        self.tab._set_entry(self.tab.entry_dxf_split_file, str(self.data_dir / "x.dxf"))
        self.tab.merge_files = [Path(shp).resolve(), (self.data_dir / "y.shp").resolve()]

        fake_cad = mock.Mock(
            total_parcels_count=1, total_clipped_area_m2=1.0, total_clipped_area_ha=0.0001, excel_report_path=Path("r.xlsx")
        )
        fake_dxf = mock.Mock(layer_feature_counts={"lines": 3}, skipped_feature_count=2, output_gpkg=Path("o.gpkg"))
        engines = {
            "simplify_vector_geometry": (self.tab._handle_simplify, Path("s.shp")),
            "convert_csv_table_to_points": (self.tab._handle_convert_csv_to_points, Path("p.gpkg")),
            "split_vector_by_attribute": (self.tab._handle_run_split_by_attribute, [Path("1.shp")]),
            "generate_cadastral_intersection_report": (self.tab._handle_run_cadastral_intersection, fake_cad),
            "split_dxf_by_geometry_type": (self.tab._handle_split_dxf_by_geometry, fake_dxf),
            "merge_vector_layers": (self.tab._handle_run_merge_vectors, Path("m.gpkg")),
        }
        with mock.patch("ui.lab.tab_vector_cad.messagebox") as tab_box, mock.patch("ui.panel_inspector.messagebox") as box:
            for name, (handler, result) in engines.items():
                with self.subTest(engine=name), mock.patch(f"ui.lab.tab_vector_cad.{name}", return_value=result) as engine:
                    handler()
                    self._pump_until_idle()
                    engine.assert_called_once()
                    self.assertEqual(engine.call_args[1]["assigned_srs"], "TWD67_121")
            box.showerror.assert_not_called()
            self.assertEqual(tab_box.showinfo.call_count, len(engines))
        self.assertIn("線 3 個；另有 2 個非點線面圖元被略過", self._log_text())

    def test_encoding_repair_message_says_what_was_done(self) -> None:
        source = write_geojson(self.data_dir / "宗地.geojson", [({"段名": "中正段"}, square(250000, 2650000, 250050, 2650050))])
        big5 = self.data_dir / "大五碼.shp"
        run_command(["ogr2ogr", "-f", "ESRI Shapefile", "-lco", "ENCODING=CP950", str(big5), str(source)])
        big5.with_suffix(".cpg").unlink(missing_ok=True)
        utf8 = convert_vector(source, self.data_dir / "已是UTF8.shp")

        expected = {big5: "已用 Big5 (CP950) 讀取來源", utf8: "不需要修復"}
        with mock.patch("ui.lab.tab_vector_cad.messagebox") as tab_box, mock.patch("ui.panel_inspector.messagebox") as box:
            for shp, phrase in expected.items():
                with self.subTest(source=shp.name):
                    tab_box.reset_mock()
                    self.tab._set_entry(self.tab.entry_simp_file, str(shp))
                    self.tab._handle_fix_encoding()
                    self._pump_until_idle()
                    box.showerror.assert_not_called()
                    self.assertIn(phrase, tab_box.showinfo.call_args[0][1])
                    out = shp.with_name(f"{shp.stem}_utf8.shp")
                    self.assertEqual(geo_io.read_attribute_rows(out)[0]["段名"], "中正段")

    def test_simplify_uses_entered_tolerance(self) -> None:
        self.assertEqual(self.tab.entry_simp_tolerance.get(), "1.0")
        shp = convert_vector(
            write_geojson(self.data_dir / "宗地.geojson", [({"段名": "中正段"}, square(250000, 2650000, 250050, 2650050))]),
            self.data_dir / "宗地.shp",
        )
        self.tab._set_entry(self.tab.entry_simp_file, str(shp))
        with mock.patch("ui.lab.tab_vector_cad.messagebox") as tab_box, mock.patch(
            "ui.lab.tab_vector_cad.simplify_vector_geometry", return_value=Path("s.shp")
        ) as engine:
            for bad in ("0", "-1", "abc", ""):
                self.tab._set_entry(self.tab.entry_simp_tolerance, bad)
                self.tab._handle_simplify()
            self.assertEqual(tab_box.showwarning.call_count, 4)
            engine.assert_not_called()

            self.tab._set_entry(self.tab.entry_simp_tolerance, "2.5")
            self.tab._handle_simplify()
            self._pump_until_idle()
            self.assertEqual(engine.call_args[1]["tolerance"], 2.5)
            self.assertEqual(engine.call_args[0][1].name, "宗地_simp2.5m.shp")
            self.assertIn("面積與長度會改變", tab_box.showinfo.call_args[0][1])


if __name__ == "__main__":
    unittest.main()
