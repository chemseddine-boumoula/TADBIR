"""Reference catalog of Algeria's 69 wilayas ('01' to '69').

Coordinates are approximate administrative centroids intended only for
placeholder GeoJSON rendering until official boundary polygons are supplied.
"""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class WilayaSpec:
    """Static metadata specification for one Algerian wilaya."""

    code: str
    name_en: str
    name_fr: str
    region: str
    centroid_lat: float
    centroid_lon: float


WILAYAS_CATALOG: tuple[WilayaSpec, ...] = (
    WilayaSpec("01", "Adrar", "Adrar", "South-West", 27.8742, -0.2939),
    WilayaSpec("02", "Chlef", "Chlef", "North-West", 36.1652, 1.3345),
    WilayaSpec("03", "Laghouat", "Laghouat", "High Plateaus", 33.8000, 2.8651),
    WilayaSpec("04", "Oum El Bouaghi", "Oum El Bouaghi", "North-East", 35.8754, 7.1135),
    WilayaSpec("05", "Batna", "Batna", "North-East", 35.5559, 6.1741),
    WilayaSpec("06", "Bejaia", "Béjaïa", "North-Center", 36.7509, 5.0567),
    WilayaSpec("07", "Biskra", "Biskra", "South-East", 34.8504, 5.7280),
    WilayaSpec("08", "Bechar", "Béchar", "South-West", 31.6167, -2.2167),
    WilayaSpec("09", "Blida", "Blida", "North-Center", 36.4700, 2.8277),
    WilayaSpec("10", "Bouira", "Bouira", "North-Center", 36.3749, 3.9020),
    WilayaSpec("11", "Tamanrasset", "Tamanrasset", "South", 22.7850, 5.5228),
    WilayaSpec("12", "Tebessa", "Tébessa", "North-East", 35.4042, 8.1242),
    WilayaSpec("13", "Tlemcen", "Tlemcen", "North-West", 34.8783, -1.3150),
    WilayaSpec("14", "Tiaret", "Tiaret", "High Plateaus", 35.3710, 1.3170),
    WilayaSpec("15", "Tizi Ouzou", "Tizi Ouzou", "North-Center", 36.7118, 4.0459),
    WilayaSpec("16", "Algiers", "Alger", "North-Center", 36.7538, 3.0588),
    WilayaSpec("17", "Djelfa", "Djelfa", "High Plateaus", 34.6728, 3.2630),
    WilayaSpec("18", "Jijel", "Jijel", "North-East", 36.8205, 5.7667),
    WilayaSpec("19", "Setif", "Sétif", "North-East", 36.1911, 5.4137),
    WilayaSpec("20", "Saida", "Saïda", "High Plateaus", 34.8303, 0.1517),
    WilayaSpec("21", "Skikda", "Skikda", "North-East", 36.8762, 6.9092),
    WilayaSpec("22", "Sidi Bel Abbes", "Sidi Bel Abbès", "North-West", 35.1899, -0.6308),
    WilayaSpec("23", "Annaba", "Annaba", "North-East", 36.9000, 7.7667),
    WilayaSpec("24", "Guelma", "Guelma", "North-East", 36.4621, 7.4261),
    WilayaSpec("25", "Constantine", "Constantine", "North-East", 36.3650, 6.6147),
    WilayaSpec("26", "Medea", "Médéa", "North-Center", 36.2642, 2.7539),
    WilayaSpec("27", "Mostaganem", "Mostaganem", "North-West", 35.9312, 0.0892),
    WilayaSpec("28", "M'Sila", "M'Sila", "High Plateaus", 35.7058, 4.5419),
    WilayaSpec("29", "Mascara", "Mascara", "North-West", 35.3966, 0.1403),
    WilayaSpec("30", "Ouargla", "Ouargla", "South-East", 31.9493, 5.3250),
    WilayaSpec("31", "Oran", "Oran", "North-West", 35.6971, -0.6308),
    WilayaSpec("32", "El Bayadh", "El Bayadh", "High Plateaus", 33.6832, 1.0193),
    WilayaSpec("33", "Illizi", "Illizi", "South-East", 26.5050, 8.4820),
    WilayaSpec("34", "Bordj Bou Arreridj", "Bordj Bou Arréridj", "North-East", 36.0732, 4.7611),
    WilayaSpec("35", "Boumerdes", "Boumerdès", "North-Center", 36.7664, 3.4772),
    WilayaSpec("36", "El Tarf", "El Tarf", "North-East", 36.7672, 8.3138),
    WilayaSpec("37", "Tindouf", "Tindouf", "South-West", 27.6711, -8.1474),
    WilayaSpec("38", "Tissemsilt", "Tissemsilt", "High Plateaus", 35.6072, 1.8108),
    WilayaSpec("39", "El Oued", "El Oued", "South-East", 33.3683, 6.8674),
    WilayaSpec("40", "Khenchela", "Khenchela", "North-East", 35.4358, 7.1433),
    WilayaSpec("41", "Souk Ahras", "Souk Ahras", "North-East", 36.2864, 7.9511),
    WilayaSpec("42", "Tipaza", "Tipaza", "North-Center", 36.5897, 2.4475),
    WilayaSpec("43", "Mila", "Mila", "North-East", 36.4503, 6.2644),
    WilayaSpec("44", "Ain Defla", "Aïn Defla", "North-Center", 36.2640, 1.9679),
    WilayaSpec("45", "Naama", "Naâma", "High Plateaus", 33.2667, -0.3167),
    WilayaSpec("46", "Ain Temouchent", "Aïn Témouchent", "North-West", 35.2975, -1.1404),
    WilayaSpec("47", "Ghardaia", "Ghardaïa", "South-Center", 32.4909, 3.6735),
    WilayaSpec("48", "Relizane", "Relizane", "North-West", 35.7373, 0.5560),
    WilayaSpec("49", "Timimoun", "Timimoun", "South-West", 29.2639, 0.2310),
    WilayaSpec("50", "Bordj Badji Mokhtar", "Bordj Badji Mokhtar", "South", 21.3289, 0.9542),
    WilayaSpec("51", "Ouled Djellal", "Ouled Djellal", "South-East", 34.4167, 5.0667),
    WilayaSpec("52", "Beni Abbes", "Béni Abbès", "South-West", 30.1322, -2.1667),
    WilayaSpec("53", "In Salah", "In Salah", "South", 27.1935, 2.4607),
    WilayaSpec("54", "In Guezzam", "In Guezzam", "South", 19.5667, 5.7667),
    WilayaSpec("55", "Touggourt", "Touggourt", "South-East", 33.1063, 6.0580),
    WilayaSpec("56", "Djanet", "Djanet", "South-East", 24.5542, 9.4847),
    WilayaSpec("57", "El M'Ghair", "El M'Ghair", "South-East", 33.9500, 5.9167),
    WilayaSpec("58", "El Meniaa", "El Meniaa", "South-Center", 30.5792, 2.8792),
    WilayaSpec("59", "Aflou", "Aflou", "High Plateaus", 34.1128, 2.1023),
    WilayaSpec("60", "Barika", "Barika", "North-East", 35.3890, 5.3658),
    WilayaSpec("61", "El Kantara", "El Kantara", "South-East", 35.2211, 5.7064),
    WilayaSpec("62", "Bir El Ater", "Bir El Ater", "North-East", 34.7449, 8.0602),
    WilayaSpec("63", "El Aricha", "El Aricha", "North-West", 34.2200, -1.2500),
    WilayaSpec("64", "Ksar Chellala", "Ksar Chellala", "High Plateaus", 35.2122, 2.3189),
    WilayaSpec("65", "Ain Ouessara", "Aïn Ouessara", "High Plateaus", 35.4514, 2.9044),
    WilayaSpec("66", "Messaad", "Messaad", "High Plateaus", 34.1543, 3.5031),
    WilayaSpec("67", "Ksar El Boukhari", "Ksar El Boukhari", "North-Center", 35.8889, 2.7491),
    WilayaSpec("68", "Bou Saada", "Bou Saâda", "High Plateaus", 35.2092, 4.1817),
    WilayaSpec("69", "El Abiodh Sidi Cheikh", "El Abiodh Sidi Cheikh", "High Plateaus", 32.8930, 0.5484),
)
